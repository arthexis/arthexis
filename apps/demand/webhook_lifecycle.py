"""Owner-bound lifecycle intents; remote mutation requires approved capability."""
import re
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from django.db.models import F

from apps.configuration.codec import ConfigurationError
from apps.governance.services import local_operation
from .github_work import PROVIDER
from .models import GitHubWebhookEnrollment, GitHubWebhookLifecycle, Repository, RepositoryRetirement

NAME = re.compile(r"arthexis/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
ACTIONS = ("enable", "status", "disable")
CODES = ("absent", "unmanaged", "conflict", "provider_unavailable", "configured", "uncertain", "readiness_unavailable")


def repository_for(name):
    if type(name) is not str or not NAME.fullmatch(name):
        raise ConfigurationError("Invalid repository.")
    rows = list(Repository.objects.filter(provider=PROVIDER, name=name).exclude(status="retired")[:2])
    if len(rows) != 1 or not 0 < rows[0].external_id < 2**53 or RepositoryRetirement.objects.filter(repository=rows[0]).exists():
        raise ConfigurationError("Repository unavailable.")
    return rows[0]


def snapshot(repo, epoch, row):
    if row and (row.repository_name, row.external_id) != (repo.name, repo.external_id):
        row = None
    enrolled = GitHubWebhookEnrollment.objects.filter(
        repository=repo, owner_epoch=epoch, active=True).exists()
    return {"repository": repo.name, "repository_id": repo.external_id,
            "command_id": str(row.command_id) if row else None,
            "action": row.action if row else None,
            "state": row.state if row else "unknown",
            "code": row.code if row else "not_requested",
            "hook_id": row.hook_id if row else None,
            "enrolled": enrolled, "delivery_verified": bool(enrolled and row and row.code == "delivery_verified" and row.verified_delivery),
            "observed_at": row.observed_at.isoformat() if row and row.observed_at else None,
            "delivery_id": str(row.verified_delivery) if row and row.verified_delivery else None,
            "verified_at": row.verified_at.isoformat() if row and row.verified_at else None}


def request(*, actor, repository, action):
    if action not in ACTIONS:
        raise ConfigurationError("Invalid lifecycle action.")
    with local_operation(actor=actor, operation="webhook."+action, resource="catalog") as auth:
        repo = repository_for(repository)
        row = GitHubWebhookLifecycle.objects.filter(repository=repo, owner_epoch=auth.owner_epoch).order_by("-pk").first()
        if action == "status":
            return snapshot(repo, auth.owner_epoch, row)
        if row and row.state == "uncertain":
            return snapshot(repo, auth.owner_epoch, row)
        if row and row.state == "pending" and (row.repository_name, row.external_id) != (repo.name, repo.external_id):
            row.state, row.code = "blocked", "identity_changed"
            row.save(update_fields=["state", "code"])
            row = None
        if row and row.state == "pending":
            if row.action != action:
                raise ConfigurationError("Conflicting lifecycle request.")
            return snapshot(repo, auth.owner_epoch, row)
        row = GitHubWebhookLifecycle.objects.create(repository=repo, owner_epoch=auth.owner_epoch,
            command_id=uuid4(), action=action, repository_name=repo.name, external_id=repo.external_id)
        return snapshot(repo, auth.owner_epoch, row)


def pending(epoch):
    rows = GitHubWebhookLifecycle.objects.filter(owner_epoch=epoch, state="pending",
        repository__name=F("repository_name"), repository__external_id=F("external_id"), repository__provider=PROVIDER).exclude(
        repository__status="retired").exclude(repository_id__in=RepositoryRetirement.objects.values("repository_id"))
    return [job(row) for row in rows.order_by("pk")[:4]]


def managed_hook(row):
    history = GitHubWebhookLifecycle.objects.filter(
        repository=row.repository, owner_epoch=row.owner_epoch,
        repository_name=row.repository_name, external_id=row.external_id,
        state__in=("configured", "disabled")).order_by("-pk").first()
    return history.hook_id if history and history.state == "configured" else None


def job(row):
    return {"repository": row.repository_name, "repository_id": row.external_id,
            "command_id": str(row.command_id), "action": row.action,
            "phase": row.code, "managed_hook_id": managed_hook(row)}


def current(epoch, command_id):
    row = GitHubWebhookLifecycle.objects.filter(command_id=command_id, owner_epoch=epoch, state="pending").first()
    if (row is None or repository_for(row.repository_name).pk != row.repository_id
            or row.repository.external_id != row.external_id):
        raise ConfigurationError("Lifecycle request changed.")
    return row


def claim(epoch, command_id):
    row = current(epoch, command_id)
    if row.code != "pending":
        raise ConfigurationError("Lifecycle write already claimed.")
    row.code = "write_claimed"
    row.save(update_fields=["code"])
    return job(row)


def finish(*, actor, epoch, command_id, code, hook_id):
    with local_operation(actor=actor, operation="webhook.collect.finish", resource="catalog") as auth:
        if auth.owner_epoch != epoch:
            raise PermissionDenied("Owner changed.")
        return _finish(epoch, command_id, code, hook_id)


def _finish(epoch, command_id, code, hook_id):
    if (code not in CODES or (hook_id is not None and
            (type(hook_id) is not int or not 0 < hook_id < 2**53))
            or (code in ("unmanaged", "configured")) != (hook_id is not None)):
        raise ConfigurationError("Invalid provider observation.")
    row = current(epoch, command_id)
    if row.code == "write_claimed" and code not in ("configured", "uncertain", "absent"):
        raise ConfigurationError("Claimed write requires reconciliation.")
    if code == "configured":
        if row.action != "enable" or (row.code != "write_claimed" and managed_hook(row) != hook_id):
            raise ConfigurationError("Unconfirmed managed hook.")
        from .github_hint_queue import configure
        from . import webhook_keys
        webhook_keys.candidates(row.external_id, row.repository_name, epoch)
        configure(None, epoch, row.external_id, True)
        row.state, row.code = "configured", "awaiting_delivery"
        previous = GitHubWebhookLifecycle.objects.filter(repository=row.repository,
            owner_epoch=epoch, repository_name=row.repository_name, external_id=row.external_id,
            state="configured", hook_id=hook_id, code="delivery_verified").order_by("-pk").first()
        if previous and previous.verified_delivery:
            row.code = "delivery_verified"
            row.verified_delivery, row.verified_at = previous.verified_delivery, previous.verified_at
    elif row.code == "write_claimed" and code == "absent" and row.action == "enable":
        raise ConfigurationError("Claimed creation outcome unknown.")
    elif code == "uncertain":
        if row.code != "write_claimed":
            raise ConfigurationError("No claimed write.")
        row.state, row.code = "uncertain", "write_outcome_unknown"
    else:
        row.state = "blocked"
        row.code = ("secret_provider_unapproved" if code == "absent" and row.action == "enable" else
                    "unmanaged_hook" if code == "unmanaged" else code)
        # Never adopt or delete an unowned hook. Preserve all hint receipts.
        if code == "absent" and row.action == "disable":
            GitHubWebhookEnrollment.objects.filter(repository=row.repository, owner_epoch=epoch, active=True).update(active=False)
            if settings.GITHUB_WEBHOOK_KEY_DIR:
                from .webhook_key_install import revoke
                revoke(repository_id=row.external_id, name=row.repository_name, epoch=epoch)
            row.state, row.code = "disabled", "absent"
    row.hook_id, row.observed_at = hook_id, timezone.now()
    row.save(update_fields=["state", "code", "hook_id", "observed_at", "verified_delivery", "verified_at"])
    return snapshot(row.repository, epoch, row)


def enable(*, actor, repository):
    return request(actor=actor, repository=repository, action="enable")


def status(*, actor, repository):
    return request(actor=actor, repository=repository, action="status")


def disable(*, actor, repository):
    return request(actor=actor, repository=repository, action="disable")


def awaiting_deliveries(epoch):
    rows = GitHubWebhookLifecycle.objects.filter(owner_epoch=epoch, state="configured",
        code="awaiting_delivery", repository__name=F("repository_name"),
        repository__external_id=F("external_id"), repository__provider=PROVIDER).exclude(
        repository__status="retired").exclude(repository_id__in=RepositoryRetirement.objects.values("repository_id"))
    result = []
    for row in rows.order_by("-pk")[:40]:
        if (GitHubWebhookLifecycle.objects.filter(repository=row.repository, owner_epoch=epoch,
                pk__gt=row.pk).exists() or not GitHubWebhookEnrollment.objects.filter(
                repository=row.repository, active=True, owner_epoch=epoch).exists()):
            continue
        result.append({"command_id":str(row.command_id), "repository":row.repository_name,
                       "repository_id":row.external_id, "hook_id":row.hook_id})
        if len(result)==4:
            break
    return result


def accept_delivery(epoch, command_id, hook_id, deliveries):
    from uuid import UUID
    from .models import GitHubRefreshHint
    row = GitHubWebhookLifecycle.objects.filter(command_id=command_id, owner_epoch=epoch,
        state="configured", code="awaiting_delivery", hook_id=hook_id).first()
    if (row is None or repository_for(row.repository_name).pk != row.repository_id
            or row.repository.external_id != row.external_id or
            GitHubWebhookLifecycle.objects.filter(repository=row.repository, owner_epoch=epoch, pk__gt=row.pk).exists()
            or type(deliveries) is not list or len(deliveries)>20):
        raise ConfigurationError("Delivery evidence unavailable.")
    for delivery in deliveries:
        if (type(delivery) is not dict or set(delivery)!={"guid","event"}
                or delivery["event"] not in ("issues","pull_request")
                or str(UUID(delivery["guid"])) != delivery["guid"]):
            raise ConfigurationError("Invalid delivery evidence.")
    for delivery in deliveries:
        if GitHubRefreshHint.objects.filter(enrollment__repository=row.repository,
                enrollment__owner_epoch=epoch, enrollment__active=True,
                delivery_id=delivery["guid"], kind="issue" if delivery["event"]=="issues" else "pull_request",
                received_at__gte=row.requested_at, reconciled_at__isnull=False).exists():
            row.code = "delivery_verified"
            row.verified_delivery = UUID(delivery["guid"])
            row.verified_at = timezone.now()
            row.save(update_fields=["code","verified_delivery","verified_at"])
            break
    return snapshot(row.repository, epoch, row)
