"""Reconcile lightweight, authenticated-source work metadata under owner admission.

The caller must be the existing trusted owner-local collector. Imported
inventory and fixture observations never grant live GitHub authority.
"""
from datetime import timedelta
from uuid import uuid4
import re

from apps.configuration.codec import ConfigurationError, digest
from django.db.models import F, Q
from django.utils import timezone

from apps.governance.services import authorize, local_operation

from .contracts import issue_payload, positive
from .models import Issue, Observation, PullRequest, Repository, RepositoryRetirement, RepositoryWorkCache
from .repository_activity import _date

MAX_WORK = 200
MAX_AGE = timedelta(minutes=5)
PROVIDER = "github-inventory-v1"


def pending_refresh(*, actor):
    """Bounded owner-local requests; one mutable row per repository."""
    auth = authorize(actor=actor, operation="github.work.pending", resource="catalog")
    rows = RepositoryWorkCache.objects.filter(owner_epoch=auth.owner_epoch,
        requested_at__isnull=False).exclude(repository__status="retired").filter(
        Q(captured_at__isnull=True) | Q(captured_at__lt=F("requested_at")))
    return list(rows.order_by("requested_at", "pk").values_list("repository__external_id", flat=True)[:8])


class WorkRefreshPending(ConfigurationError):
    """Scoped source refresh is queued; retry the same reviewed command."""


def request_refresh(*, actor, repository_id, key="", issues=(), pulls=()):
    """Request fresh evidence without networking inside a DB transaction."""
    issues, pulls = sorted(set(issues)), sorted(set(pulls))
    if len(issues) + len(pulls) > MAX_WORK or any(positive(i) != i for i in issues + pulls):
        raise ConfigurationError("Selected work exceeds budget.")
    if type(key) is not str or len(key) > 100:
        raise ConfigurationError("Invalid work request key.")
    with local_operation(actor=actor, operation="github.work.request", resource=f"github:{repository_id}") as auth:
        repo = Repository.objects.get(pk=repository_id, provider=PROVIDER)
        if repo.status == "retired" or RepositoryRetirement.objects.filter(repository=repo).exists():
            raise ConfigurationError("Repository retiring or retired.")
        if (Issue.objects.filter(repository=repo, external_id__in=issues).count() != len(issues)
                or PullRequest.objects.filter(repository=repo, external_id__in=pulls).count() != len(pulls)):
            raise ConfigurationError("Selected work identity changed.")
        cache, _ = RepositoryWorkCache.objects.get_or_create(repository=repo)
        done = cache.captured_at is not None and cache.requested_at is not None and cache.captured_at >= cache.requested_at
        invalid = False
        if done:
            try:
                invalid = current(repo) is None
            except ConfigurationError:
                invalid = True
        if (cache.refresh_id is None or cache.owner_epoch != auth.owner_epoch
                or cache.request_key != key or cache.selected_issues != issues or cache.selected_pulls != pulls
                or done and (invalid or not key or timezone.now() - cache.captured_at > MAX_AGE)):
            cache.refresh_id = uuid4()
            cache.request_key = key
            cache.selected_issues = issues
            cache.selected_pulls = pulls
            cache.requested_at = timezone.now()
            cache.owner_epoch = auth.owner_epoch
            cache.save(update_fields=["refresh_id", "request_key", "requested_at", "owner_epoch", "selected_issues", "selected_pulls"])
        return str(cache.refresh_id)


def scope(*, actor, repository_id):
    with local_operation(actor=actor, operation="github.work.scope", resource=f"github:{repository_id}") as auth:
        repo = Repository.objects.get(provider=PROVIDER, external_id=positive(repository_id))
        if repo.status == "retired":
            raise ConfigurationError("Repository retired.")
        cache = RepositoryWorkCache.objects.filter(repository=repo, owner_epoch=auth.owner_epoch).first()
        selected = cache.selected_issues if cache else []
        tracked = list(Issue.objects.filter(repository=repo).filter(Q(state="open") | Q(external_id__in=selected)).order_by("number")
                       .values("external_id", "number")[:MAX_WORK + 1])
        if len(tracked) > MAX_WORK:
            raise ConfigurationError("Tracked work exceeds budget.")
        pull_ids = cache.selected_pulls if cache else []
        prior = cache or RepositoryWorkCache.objects.filter(repository=repo).first()
        tracked_pulls = _tracked_pulls(repo, prior, pull_ids)
        return {"id": repo.external_id, "name": repo.name,
                "refresh_id": str(cache.refresh_id) if cache and cache.refresh_id else None,
                "tracked": [{"id": row["external_id"], "number": row["number"]} for row in tracked],
                "tracked_pulls": tracked_pulls}


def _tracked_pulls(repo, cache, selected):
    # Old cache rows require an explicit read on the first upgraded capture too.
    identities = {row["id"]: row["number"] for row in cache.open_pulls} if cache else {}
    rows = PullRequest.objects.filter(repository=repo).filter(
        Q(live_projection__state="open") | Q(external_id__in=selected))
    for row in rows.order_by("number")[:MAX_WORK + 1]:
        if identities.setdefault(row.external_id, row.number) != row.number:
            raise ConfigurationError("Tracked pull identity changed.")
    if len(identities) > MAX_WORK or not set(selected).issubset(identities):
        raise ConfigurationError("Tracked pull scope exceeds budget or identity changed.")
    return [{"id": ident, "number": number} for ident, number in sorted(identities.items(), key=lambda item: item[1])]


def apply_issues(repo, rows, captured):
    """Apply authenticated issue observations inside an owner transaction."""
    created = changed = 0
    for row in rows:
        stamp = issue_payload(row)
        fingerprint = digest(row)
        issue = Issue.objects.filter(provider=PROVIDER, external_id=row["id"]).first()
        if PullRequest.objects.filter(repository=repo, number=row["number"]).exists():
            raise ConfigurationError("Issue number conflicts with pull identity.")
        if Issue.objects.filter(repository=repo, number=row["number"]).exclude(
                provider=PROVIDER, external_id=row["id"]).exists():
            raise ConfigurationError("Issue number collision.")
        if issue is not None:
            if (issue.repository_id != repo.pk or issue.number != row["number"]
                    or (issue.observed_at is not None and captured < issue.observed_at)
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
    return created, changed


def reconcile(*, actor, repository_id, document, background=False):
    """Update current issue projections; keep immutable prior observations."""
    if type(document) is not dict or set(document) != {"id", "name", "captured_at", "issues", "pulls", "refresh_id"}:
        raise ConfigurationError("Invalid work snapshot.")
    if document["id"] != positive(repository_id):
        raise ConfigurationError("Repository identity changed.")
    captured = _date(document["captured_at"])
    now = timezone.now()
    if captured > now or now - captured > MAX_AGE:
        raise ConfigurationError("Work capture expired.")
    rows, pulls = document["issues"], document["pulls"]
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
        fields = {"id", "number", "state", "head", "base", "updated_at"}
        if type(row) is not dict or set(row) not in (fields, fields | {"merge_commit"}):
            raise ConfigurationError("Invalid pull identity.")
        if "merge_commit" in row:
            from .change_fixtures import _sha
            _sha(row["merge_commit"])
            if row["state"] != "merged":
                raise ConfigurationError("Nonmerged pull cannot assert merge commit.")
        if (row["state"] not in ("open", "closed", "merged") or _date(row["updated_at"]) > captured
                or any(type(row[k]) is not str or not re.fullmatch(r"[0-9a-f]{40}", row[k]) for k in ("head", "base"))):
            raise ConfigurationError("Invalid pull revision.")
        ident, number = positive(row["id"]), positive(row["number"])
        if ident in pull_ids or number in numbers:
            raise ConfigurationError("Conflicting pull identity.")
        pull_ids.add(ident)
        numbers.add(number)
    with local_operation(actor=actor, operation="github.work.reconcile", resource=f"github:{repository_id}") as auth:
        repo = Repository.objects.get(provider=PROVIDER, external_id=repository_id, name=document["name"])
        if repo.status == "retired":
            raise ConfigurationError("Repository retired.")
        prior = RepositoryWorkCache.objects.filter(repository=repo).first()
        expected = str(prior.refresh_id) if prior and prior.owner_epoch == auth.owner_epoch and prior.refresh_id else None
        if document["refresh_id"] != expected or (expected and captured < prior.requested_at):
            raise ConfigurationError("Work refresh request changed.")
        if prior is not None and prior.captured_at is not None and captured <= prior.captured_at:
            raise ConfigurationError("Out-of-order work capture.")
        if background and expected and (prior.captured_at is None or prior.captured_at < prior.requested_at):
            raise ConfigurationError("Explicit work refresh pending.")
        if prior:
            prior_pulls = {row["number"]: row for row in prior.pulls}
            for row in pulls:
                old = prior_pulls.get(row["number"])
                if old and (old["id"] != row["id"] or _date(row["updated_at"]) < _date(old["updated_at"])):
                    raise ConfigurationError("Pull identity or revision conflict.")
        selected = prior.selected_issues if expected else []
        selected_pulls = prior.selected_pulls if expected else []
        tracked = set(Issue.objects.filter(repository=repo).filter(
            Q(state="open") | Q(external_id__in=selected)).values_list("external_id", flat=True))
        if not set(selected).issubset(tracked) or not set(selected_pulls).issubset(pull_ids):
            raise ConfigurationError("Selected work missing.")
        for tracked_pull in _tracked_pulls(repo, prior, selected_pulls):
            if not any(row["id"] == tracked_pull["id"] and row["number"] == tracked_pull["number"] for row in pulls):
                raise ConfigurationError("Missing explicit observation of tracked pull.")
        if not tracked.issubset(identities):
            raise ConfigurationError("Missing explicit observation of tracked issue.")
        # Retain the native identity, not a synthetic check or merge observation.
        for row in pulls:
            pull = PullRequest.objects.filter(external_id=row["id"]).first()
            if (pull is not None and (pull.repository_id != repo.pk or pull.number != row["number"])
                    or PullRequest.objects.filter(repository=repo, number=row["number"]).exclude(
                        external_id=row["id"]).exists()
                    or Issue.objects.filter(repository=repo, number=row["number"]).exists()):
                raise ConfigurationError("Pull identity or number conflict.")
            if pull is None:
                pull = PullRequest(repository=repo, external_id=row["id"], number=row["number"])
            if (pull.live_observed_at is not None and captured < pull.live_observed_at
                    or pull.live_projection and _date(row["updated_at"]) < _date(pull.live_projection["updated_at"])):
                raise ConfigurationError("Pull revision conflict.")
            pull.live_projection = row
            pull.live_observed_at = captured
            pull.save()
        created, changed = apply_issues(repo, rows, captured)
        known_rows = sorted((row for row in rows if row["state"] == "open" or row["id"] in selected),
                            key=lambda row: row["number"])
        pulls = sorted((row for row in pulls if row["state"] == "open" or row["id"] in selected_pulls),
                       key=lambda row: row["number"])
        membership = digest({"repository_id": repository_id, "issues": known_rows, "pulls": pulls})
        defaults = {"captured_at": captured, "membership_digest": membership, "pulls": pulls,
                    "owner_epoch": auth.owner_epoch}
        if not expected:
            defaults.update(refresh_id=None, request_key="", requested_at=None, selected_issues=[], selected_pulls=[])
        if background and expected:
            if membership == prior.membership_digest:
                # A background observation must not renew a reviewed capture.
                defaults["captured_at"] = prior.captured_at
            else:
                defaults.update(refresh_id=None, request_key="", requested_at=None)
        RepositoryWorkCache.objects.update_or_create(repository=repo, defaults=defaults)
        return {"created": created, "changed": changed, "membership_digest": membership,
                "open_issues": sum(row["state"] == "open" for row in rows),
                "open_pulls": sum(row["state"] == "open" for row in pulls)}


def current(repository):
    """Return compact current membership; callers may not use age alone as write authority."""
    cache = RepositoryWorkCache.objects.filter(repository=repository).first()
    if cache is None or cache.captured_at is None:
        return None
    rows = list(Issue.objects.filter(repository=repository).filter(
        Q(state="open") | Q(external_id__in=cache.selected_issues)).order_by("number")[:MAX_WORK + 1])
    if len(rows) + len(cache.pulls) > MAX_WORK:
        raise ConfigurationError("Work scope exceeds budget.")
    issues = [{"id": row.external_id, "repository_id": repository.external_id,
               "number": row.number, "title": row.title, "state": row.state,
               "updated_at": row.remote_updated_at.isoformat().replace("+00:00", "Z")}
              for row in rows]
    projections = {row.external_id: row.live_projection for row in PullRequest.objects.filter(
        repository=repository, external_id__in=[item["id"] for item in cache.pulls])}
    open_ids = set(PullRequest.objects.filter(repository=repository, live_projection__state="open")
                   .values_list("external_id", flat=True)[:MAX_WORK + 1])
    if (open_ids != {item["id"] for item in cache.open_pulls}
            or any(projections.get(item["id"]) != item for item in cache.pulls)):
        raise ConfigurationError("Pull projection changed or requires refresh.")
    fingerprint = digest({"repository_id": repository.external_id, "issues": issues,
                          "pulls": cache.pulls})
    if (fingerprint != cache.membership_digest or any(row.conflict for row in rows)
            or not set(cache.selected_issues).issubset({row.external_id for row in rows})
            or not set(cache.selected_pulls).issubset({row["id"] for row in cache.pulls})):
        raise ConfigurationError("Work cache membership changed; refresh required.")
    return cache


def require_current(repository, expected_digest=None, *, refresh_id=None, key=None):
    cache = current(repository)
    now = timezone.now()
    from apps.governance.models import OwnerState

    if (cache is None or cache.owner_epoch != OwnerState.objects.get(pk=1).epoch
            or cache.requested_at is not None and cache.captured_at < cache.requested_at
            or refresh_id is not None and str(cache.refresh_id) != refresh_id
            or key is not None and cache.request_key != key
            or cache.captured_at > now or now - cache.captured_at > MAX_AGE
            or expected_digest is not None and cache.membership_digest != expected_digest):
        raise ConfigurationError("Fresh scoped work refresh required.")
    return cache


def _selection(repository_ids, repo):
    if type(repository_ids) is dict:
        return repository_ids[repo.pk]
    return {"issues": (), "pulls": ()}


def prepare(*, actor, repository_ids, key):
    """Queue all affected scopes before entering a write transaction."""
    pending = False
    for repo in Repository.objects.filter(pk__in=set(repository_ids), provider=PROVIDER).order_by("pk"):
        ticket = request_refresh(actor=actor, repository_id=repo.pk, key=key, **_selection(repository_ids, repo))
        try:
            require_current(repo, refresh_id=ticket, key=key)
        except ConfigurationError:
            pending = True
    if pending:
        raise WorkRefreshPending("Scoped GitHub refresh requested; retry the same command.")


def evidence(repository_ids, *, key=None):
    """Bind exact current work digests within the owner-governed transaction."""
    result = []
    for repo in Repository.objects.filter(pk__in=set(repository_ids), provider=PROVIDER).order_by("pk"):
        cache = require_current(repo, key=key)
        selected = _selection(repository_ids, repo)
        if (cache.selected_issues != sorted(set(selected["issues"]))
                or cache.selected_pulls != sorted(set(selected["pulls"]))):
            raise ConfigurationError("Work selection changed; refresh required.")
        result.append({"repository_id": repo.pk, "digest": cache.membership_digest})
    return result


def selected_evidence(repository_ids):
    """Fingerprint only exact linked work for durable acceptance comparisons.

    The enclosing write must first verify its complete phase-bound scope.
    A read-only currentness check may conservatively fail on missing coverage.
    """
    result = []
    for repo in Repository.objects.filter(pk__in=set(repository_ids), provider=PROVIDER).order_by("pk"):
        cache = require_current(repo)
        selection = _selection(repository_ids, repo)
        issues = sorted(set(selection["issues"]))
        pulls = sorted(set(selection["pulls"]))
        rows = list(Issue.objects.filter(repository=repo, external_id__in=issues).order_by("external_id"))
        projected_pulls = sorted((row for row in cache.pulls if row["id"] in pulls), key=lambda row: row["id"])
        if (len(rows) != len(issues) or len(projected_pulls) != len(pulls)
                or any(row.conflict or (row.state != "open" and row.external_id not in cache.selected_issues)
                       for row in rows)):
            raise ConfigurationError("Exact linked work evidence unavailable.")
        result.append({"repository_id": repo.pk, "digest": digest({
            "repository_id": repo.external_id,
            "issues": [{"id": row.external_id, "number": row.number, "title": row.title,
                        "state": row.state, "updated_at": row.remote_updated_at.isoformat()} for row in rows],
            "pulls": projected_pulls,
        })})
    return result
