"""Reconcile lightweight, authenticated-source work metadata under owner admission.

The caller must be the existing trusted owner-local collector. Imported
inventory and fixture observations never grant live GitHub authority.
"""
from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import local_operation
from django.utils import timezone

from .contracts import issue_payload, positive
from .models import Issue, Observation, Repository
from .repository_activity import _date

MAX_WORK = 1000
PROVIDER = "github-inventory-v1"


def scope(*, actor, repository_id):
    with local_operation(actor=actor, operation="github.work.scope", resource=f"github:{repository_id}"):
        repo = Repository.objects.get(provider=PROVIDER, external_id=positive(repository_id))
        if repo.status == "retired":
            raise ConfigurationError("Repository retired.")
        tracked = list(Issue.objects.filter(repository=repo, state="open").order_by("number")
                       .values("external_id", "number")[:MAX_WORK + 1])
        if len(tracked) > MAX_WORK:
            raise ConfigurationError("Tracked work exceeds budget.")
        return {"id": repo.external_id, "name": repo.name,
                "tracked": [{"id": row["external_id"], "number": row["number"]} for row in tracked]}


def reconcile(*, actor, repository_id, document):
    """Update current issue projections; keep immutable prior observations."""
    if type(document) is not dict or set(document) != {"id", "name", "captured_at", "issues", "open_pulls"}:
        raise ConfigurationError("Invalid work snapshot.")
    if document["id"] != positive(repository_id):
        raise ConfigurationError("Repository identity changed.")
    captured = _date(document["captured_at"])
    from datetime import timedelta
    now = timezone.now()
    if captured > now or now - captured > timedelta(minutes=5):
        raise ConfigurationError("Work capture expired.")
    rows, pulls = document["issues"], document["open_pulls"]
    if type(rows) is not list or type(pulls) is not list or len(rows) + len(pulls) > MAX_WORK:
        raise ConfigurationError("Invalid work budget.")
    identities, numbers = set(), set()
    for row in rows:
        stamp = issue_payload(row)
        if (row["repository_id"] != repository_id or stamp > captured
                or row["id"] in identities or row["number"] in numbers):
            raise ConfigurationError("Conflicting issue identity.")
        identities.add(row["id"])
        numbers.add(row["number"])
    pull_ids = set()
    for row in pulls:
        if type(row) is not dict or set(row) != {"id", "number"}:
            raise ConfigurationError("Invalid pull identity.")
        ident, number = positive(row["id"]), positive(row["number"])
        if ident in pull_ids or number in numbers:
            raise ConfigurationError("Conflicting pull identity.")
        pull_ids.add(ident)
        numbers.add(number)
    with local_operation(actor=actor, operation="github.work.reconcile", resource=f"github:{repository_id}"):
        repo = Repository.objects.get(provider=PROVIDER, external_id=repository_id, name=document["name"])
        if repo.status == "retired":
            raise ConfigurationError("Repository retired.")
        tracked = set(Issue.objects.filter(repository=repo, state="open").values_list("external_id", flat=True))
        if not tracked.issubset(identities):
            raise ConfigurationError("Missing explicit observation of tracked open issue.")
        created = changed = 0
        for row in rows:
            stamp = issue_payload(row)
            fingerprint = digest(row)
            issue = Issue.objects.filter(provider=PROVIDER, external_id=row["id"]).first()
            if Issue.objects.filter(repository=repo, number=row["number"]).exclude(
                    provider=PROVIDER, external_id=row["id"]).exists():
                raise ConfigurationError("Issue number collision.")
            if issue is not None:
                if (issue.repository_id != repo.pk or issue.number != row["number"]
                        or stamp < issue.remote_updated_at
                        or (stamp == issue.remote_updated_at and issue.payload_digest != fingerprint)):
                    raise ConfigurationError("Issue identity or revision conflict.")
                if fingerprint == issue.payload_digest and not issue.conflict:
                    issue.observed_at = captured
                    issue.save(update_fields=["observed_at"])
                    continue
            fields = dict(title=row["title"], state=row["state"], remote_updated_at=stamp,
                          payload_digest=fingerprint, observed_at=captured, conflict=False)
            if issue is None:
                issue = Issue.objects.create(provider=PROVIDER, external_id=row["id"],
                    repository=repo, number=row["number"], **fields)
                created += 1
            else:
                for key, value in fields.items():
                    setattr(issue, key, value)
                issue.save(update_fields=list(fields))
                changed += 1
            Observation.objects.create(issue=issue, repository=repo, source="github-live",
                result="current", payload=row, payload_digest=fingerprint)
        return {"created": created, "changed": changed,
                "open_issues": sum(row["state"] == "open" for row in rows),
                "open_pulls": len(pulls)}
