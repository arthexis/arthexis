"""Explicit issue source reads, never authority from GitHub prose."""
import re
from uuid import uuid4

from django.utils import timezone
from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import local_operation
from .contracts import positive, issue_payload
from .github_work import PROVIDER, MAX_AGE
from .models import Repository, RepositoryRetirement, IssueDriveSourceRequest, IssueDriveSource, Issue
from .repository_activity import _date

LOCATOR = re.compile(r"(?:https://github\.com/)?(arthexis/[A-Za-z0-9][A-Za-z0-9_.-]{0,99})(?:/issues/|#)([1-9][0-9]{0,15})")


def identity(locator):
    """Accept a canonical GitHub issue URL or owner/repo#number."""
    match = LOCATOR.fullmatch(locator) if isinstance(locator, str) else None
    if not match:
        raise ConfigurationError("Invalid GitHub issue locator.")
    return match[1].lower(), positive(int(match[2]))


def repository(locator):
    name, number = identity(locator)
    # The canonical GitHub inventory deliberately leaves repositories disabled:
    # this owner-scoped exact read uses the existing collector, not fixture polling
    # or provider execution authority. Resolve identity before checking lifecycle.
    rows = list(Repository.objects.filter(provider=PROVIDER, name__iexact=name)[:2])
    if len(rows) != 1:
        raise ConfigurationError("Issue repository is outside active catalog scope.")
    repo = rows[0]
    if (repo.enabled or repo.status != "inventory-only"
            or not 0 < repo.external_id < 2**53
            or RepositoryRetirement.objects.filter(repository=repo).exists()):
        raise ConfigurationError("Issue repository is outside active catalog scope.")
    return repo, number


def _metadata_changed(row):
    if not row.source_id:
        return False
    observed = Issue.objects.filter(repository=row.repository, number=row.number).first()
    return bool(observed and (observed.external_id != row.source.external_id or observed.conflict
        or observed.remote_updated_at > _date(row.source.document["updated_at"])
        or observed.state != row.source.document["state"]))


def lookup(*, actor, locator):
    """Queue an exact source read or return its current owner-scoped revision."""
    with local_operation(actor=actor, operation="drive.issue.lookup", resource="catalog") as auth:
        repo, number = repository(locator)
        row = IssueDriveSourceRequest.objects.filter(repository=repo, number=number).first()
        now = timezone.now()
        if (not row or row.owner_epoch != auth.owner_epoch or
                row.status != "pending" and _metadata_changed(row) or
                now - row.requested_at > MAX_AGE and
                (row.captured_at is None or now - row.captured_at > MAX_AGE)):
            row, _ = IssueDriveSourceRequest.objects.update_or_create(repository=repo, number=number,
                defaults=dict(request_id=uuid4(), requested_at=now, owner_epoch=auth.owner_epoch,
                              status="pending", captured_at=None, source=None))
        return {"status": row.status, "request_id": str(row.request_id),
                "source": row.source.document if row.source_id else None,
                "source_digest": row.source.digest if row.source_id else None}


def pending(*, actor):
    """Return a bounded owner-scoped exact-read queue."""
    with local_operation(actor=actor, operation="drive.issue.collect", resource="catalog") as auth:
        return [{"request_id": str(r.request_id), "id": r.repository.external_id,
                 "name": r.repository.name, "number": r.number} for r in
                IssueDriveSourceRequest.objects.filter(owner_epoch=auth.owner_epoch, status="pending")
                .select_related("repository").order_by("requested_at")[:8]]


def finish(*, actor, document):
    """Accept a bounded exact response only from the trusted local collector."""
    if type(document) is not dict or set(document) != {"request_id", "id", "name", "number",
                                                      "captured_at", "issue"}:
        raise ConfigurationError("Invalid issue source response.")
    with local_operation(actor=actor, operation="drive.issue.collect", resource="catalog") as auth:
        repo, number = repository(f'{document["name"]}#{positive(document["number"])}')
        row = IssueDriveSourceRequest.objects.filter(repository=repo, number=number,
            request_id=document["request_id"], owner_epoch=auth.owner_epoch, status="pending").first()
        captured = _date(document["captured_at"])
        now = timezone.now()
        if (row is None or repo.external_id != document["id"] or captured < row.requested_at
                or captured > now or now - captured > MAX_AGE):
            raise ConfigurationError("Stale or mismatched issue source response.")
        issue = document["issue"]
        source = None
        status = "missing"
        if issue is not None:
            if type(issue) is not dict or set(issue) != {"id", "repository_id", "number",
                    "title", "state", "updated_at", "body"}:
                raise ConfigurationError("Invalid exact issue payload.")
            body = issue["body"]
            if type(body) is not str or len(body) > 16000:
                raise ConfigurationError("Issue body exceeds source budget.")
            metadata = {k: v for k, v in issue.items() if k != "body"}
            stamp = issue_payload(metadata)
            if issue["repository_id"] != repo.external_id or issue["number"] != number or stamp > captured:
                raise ConfigurationError("Issue source identity changed.")
            prior = IssueDriveSource.objects.filter(repository=repo, number=number).order_by("-pk").first()
            if prior and (prior.external_id != issue["id"] or
                          _date(prior.document["updated_at"]) > stamp or
                          _date(prior.document["updated_at"]) == stamp and prior.digest != digest(issue)):
                raise ConfigurationError("Issue source revision conflict.")
            source, _ = IssueDriveSource.objects.get_or_create(repository=repo, number=number,
                digest=digest(issue), owner_epoch=auth.owner_epoch,
                defaults={"external_id": issue["id"], "document": issue})
            status = issue["state"]
        row.source, row.status, row.captured_at = source, status, captured
        row.save(update_fields=["source", "status", "captured_at"])
        return {"status": status, "source_digest": source.digest if source else None}


def require_source(locator, expected_digest, epoch):
    """Reject stale, closed, missing, or superseded selected source."""
    repo, number = repository(locator)
    row = IssueDriveSourceRequest.objects.filter(repository=repo, number=number,
        owner_epoch=epoch, status="open", source__digest=expected_digest).select_related("source").first()
    now = timezone.now()
    if (not row or not row.captured_at or row.captured_at > now
            or now - row.captured_at > MAX_AGE):
        raise ConfigurationError("Fresh open issue source required; look up again.")
    if _metadata_changed(row):
        raise ConfigurationError("Issue metadata changed; refresh exact source.")
    return row.source


def current_binding(story, epoch):
    """Validate source pins in all existing Drive context and checkpoint paths."""
    from .models import IssueDriveBinding
    binding = IssueDriveBinding.objects.filter(story_revision=story).select_related("source__repository").first()
    if binding is None and IssueDriveBinding.objects.filter(story_revision__item=story.item).exists():
        raise ConfigurationError("Issue story revision lacks source provenance.")
    if binding:
        source = binding.source
        require_source(f"{source.repository.name}#{source.number}", source.digest, epoch)
        if binding.owner_epoch != epoch:
            raise ConfigurationError("Issue Drive belongs to a superseded owner.")
    return binding
