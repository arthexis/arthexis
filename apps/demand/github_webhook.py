"""Signed notifications are hints, never projection evidence."""
import hashlib
import hmac
import json
import re
from uuid import UUID
from django.conf import settings
from django.db import transaction, OperationalError
from django.db.models import F
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from apps.configuration.codec import ConfigurationError
from apps.governance.models import OwnerState
from arthexis.public_web import public_view
from . import webhook_keys
from .contracts import positive, repository_name
from .github_work import PROVIDER
from .models import GitHubRefreshHint, GitHubWebhookEnrollment, RepositoryRetirement

MAX_BODY = 128 * 1024
MAX_PENDING = 1000
EVENTS = {"issues": "issue", "pull_request": "pull_request"}


def decode(body, signature, event, delivery, secret):
    """Validate signature over the raw body before parsing identities."""
    if (len(body) > MAX_BODY or event not in EVENTS
            or not re.fullmatch(r"sha256=[0-9a-f]{64}", signature or "")
            or not hmac.compare_digest(signature, "sha256=" + hmac.new(
                secret, body, hashlib.sha256).hexdigest())):
        raise ConfigurationError("Invalid webhook signature or event.")
    try:
        ident = UUID(delivery)
        if str(ident) != delivery:
            raise ValueError
        payload = json.loads(body.decode("utf-8"))
        repo = payload["repository"]
        item = payload[EVENTS[event]]
        number = positive(item["number"])
        if event == "pull_request":
            if (positive(payload["number"]) != number
                    or positive(item["base"]["repo"]["id"]) != positive(repo["id"])
                    or item["base"]["repo"]["full_name"] != repo["full_name"]):
                raise ValueError
        elif "pull_request" in item:
            raise ValueError
        return ident, positive(repo["id"]), repository_name(repo["full_name"]), EVENTS[event], positive(item["id"]), number
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        raise ConfigurationError("Invalid webhook identity.") from exc


@csrf_exempt
@public_view
@require_POST
def receive(request):
    """Accept signed notifications only for explicitly enrolled repositories."""
    if not settings.GITHUB_WEBHOOK_KEY_DIR and not (
            settings.GITHUB_WEBHOOK_SECRET and settings.GITHUB_WEBHOOK_LEGACY_SCOPE):
        return HttpResponse(status=404)
    if request.content_type != "application/json":
        return HttpResponse(status=415)
    try:
        body = request.read(MAX_BODY + 1)
        if len(body) > MAX_BODY:
            return HttpResponse(status=413)
        event = request.headers.get("X-GitHub-Event")
        signature = request.headers.get("X-Hub-Signature-256")
        if event not in (*EVENTS, "ping") or not re.fullmatch(r"sha256=[0-9a-f]{64}", signature or ""):
            return HttpResponse(status=400)
        # Untrusted identity is used ONLY to locate a bounded candidate key.
        repo = json.loads(body.decode("utf-8"))["repository"]
        repo_id, name = positive(repo["id"]), repository_name(repo["full_name"])
        state = OwnerState.objects.filter(pk=1).first()
        if state is None or not GitHubWebhookEnrollment.objects.filter(
                repository__provider=PROVIDER, repository__external_id=repo_id,
                repository__name=name, owner_epoch=state.epoch, active=True).exclude(
                repository__status="retired").exists():
            return HttpResponse(status=404)
        keys = webhook_keys.candidates(repo_id, name, state.epoch)
        matched = [key for key in keys if hmac.compare_digest(
            signature, "sha256=" + hmac.new(key, body, hashlib.sha256).hexdigest())]
        if not matched:
            return HttpResponse(status=400)
        if event == "ping":
            raw_id = request.headers.get("X-GitHub-Delivery")
            if str(UUID(raw_id)) != raw_id or RepositoryRetirement.objects.filter(
                    repository__provider=PROVIDER, repository__external_id=repo_id).exists():
                return HttpResponse(status=400)
            # A signed ping is readiness only; it never creates a work receipt.
            return HttpResponse(status=202)
        delivery, repo_id, name, kind, item_id, number = decode(
            body, signature, event, request.headers.get("X-GitHub-Delivery"), matched[0])
        return enqueue(delivery, repo_id, name, kind, item_id, number,
                       expected_epoch=state.epoch)
    except webhook_keys.KeyUnavailable:
        return HttpResponse(status=404)
    except (ConfigurationError, OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return HttpResponse(status=400)
    except OperationalError:
        return HttpResponse(status=503)


def enqueue(delivery, repo_id, name, kind, item_id, number, *, expected_epoch):
    with transaction.atomic():
        # Match the existing SQLite owner lock before reading or writing hints.
        OwnerState.objects.filter(pk=1).update(epoch=F("epoch"))
        state = OwnerState.objects.filter(pk=1).first()
        if state is None or state.epoch != expected_epoch:
            return HttpResponse(status=404)
        enrollment = GitHubWebhookEnrollment.objects.select_for_update().filter(
            repository__provider=PROVIDER, repository__external_id=repo_id,
            repository__name=name, active=True, owner_epoch=state.epoch).exclude(
            repository__status="retired").first()
        if enrollment is None or RepositoryRetirement.objects.filter(
                repository_id=enrollment.repository_id).exists():
            return HttpResponse(status=404)
        existing = GitHubRefreshHint.objects.filter(delivery_id=delivery).first()
        if existing:
            same = (existing.enrollment_id, existing.kind, existing.external_id, existing.number) == (
                enrollment.pk, kind, item_id, number)
            return HttpResponse(status=202 if same else 409)
        if GitHubRefreshHint.objects.filter(enrollment=enrollment, processed_at__isnull=True).count() >= MAX_PENDING:
            return HttpResponse(status=503)
        GitHubRefreshHint.objects.create(enrollment=enrollment, delivery_id=delivery,
                                         kind=kind, external_id=item_id, number=number)
    return HttpResponse(status=202)
