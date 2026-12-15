"""Owner-bound lifecycle intents; remote mutation requires approved capability."""
import re
from uuid import uuid4

from django.core.exceptions import PermissionDenied
from django.utils import timezone
from django.db.models import F

from apps.configuration.codec import ConfigurationError
from apps.governance.services import local_operation
from .github_work import PROVIDER
from .models import GitHubWebhookEnrollment, GitHubWebhookLifecycle, Repository, RepositoryRetirement

NAME = re.compile(r"arthexis/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
ACTIONS = ("enable", "status", "disable")
CODES = ("absent", "unmanaged", "conflict", "provider_unavailable")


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
            "enrolled": enrolled, "delivery_verified": False,
            "observed_at": row.observed_at.isoformat() if row and row.observed_at else None}


def request(*, actor, repository, action):
    if action not in ACTIONS:
        raise ConfigurationError("Invalid lifecycle action.")
    with local_operation(actor=actor, operation="webhook."+action, resource="catalog") as auth:
        repo = repository_for(repository)
        row = GitHubWebhookLifecycle.objects.filter(repository=repo, owner_epoch=auth.owner_epoch).order_by("-pk").first()
        if action == "status":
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
    return [{"repository": row.repository_name, "repository_id": row.external_id,
             "command_id": str(row.command_id), "action": row.action} for row in rows.order_by("pk")[:4]]


def finish(*, actor, epoch, command_id, code, hook_id):
    with local_operation(actor=actor, operation="webhook.collect.finish", resource="catalog") as auth:
        if auth.owner_epoch != epoch:
            raise PermissionDenied("Owner changed.")
        return _finish(epoch, command_id, code, hook_id)


def _finish(epoch, command_id, code, hook_id):
    if (code not in CODES or (hook_id is not None and
            (type(hook_id) is not int or not 0 < hook_id < 2**53))
            or (code == "unmanaged") != (hook_id is not None)):
        raise ConfigurationError("Invalid provider observation.")
    row = GitHubWebhookLifecycle.objects.filter(command_id=command_id, owner_epoch=epoch, state="pending").first()
    if (row is None or repository_for(row.repository_name).pk != row.repository_id
            or row.repository.external_id != row.external_id):
        raise ConfigurationError("Lifecycle request changed.")
    row.state = "blocked"
    row.code = ("secret_provider_unapproved" if code == "absent" and row.action == "enable" else
                "unmanaged_hook" if code == "unmanaged" else code)
    # Never adopt or delete an unowned hook. Preserve all hint receipts.
    if code == "absent" and row.action == "disable":
        GitHubWebhookEnrollment.objects.filter(repository=row.repository, owner_epoch=epoch, active=True).update(active=False)
        row.state, row.code = "disabled", "absent"
    row.hook_id, row.observed_at = hook_id, timezone.now()
    row.save(update_fields=["state", "code", "hook_id", "observed_at"])
    return snapshot(row.repository, epoch, row)


def enable(*, actor, repository):
    return request(actor=actor, repository=repository, action="enable")


def status(*, actor, repository):
    return request(actor=actor, repository=repository, action="status")


def disable(*, actor, repository):
    return request(actor=actor, repository=repository, action="disable")
