"""Owner-local collection of bounded, coalesced work hints."""
from datetime import timedelta
from django.db.models import Exists, OuterRef, Q, F
from django.utils import timezone
from apps.configuration.codec import ConfigurationError
from . import github_work
from .models import GitHubRefreshHint, GitHubWebhookEnrollment, Repository, RepositoryRetirement, Issue

REPAIR_INTERVAL = timedelta(hours=24)
BATCH = 50


def enrolled(epoch):
    return GitHubWebhookEnrollment.objects.filter(active=True, owner_epoch=epoch,
        repository__provider=github_work.PROVIDER).exclude(repository__status="retired").exclude(
        repository_id__in=RepositoryRetirement.objects.values("repository_id"))


def configure(actor, epoch, repository_id, active):
    repo = Repository.objects.get(external_id=repository_id, provider=github_work.PROVIDER)
    if repo.status == "retired" or RepositoryRetirement.objects.filter(repository=repo).exists():
        raise ConfigurationError("Repository unavailable.")
    row, _ = GitHubWebhookEnrollment.objects.get_or_create(repository=repo, defaults={"owner_epoch": epoch})
    if row.owner_epoch != epoch or row.active != active:
        row.repaired_at = None
        row.owner_epoch = epoch
        row.active = active
        row.save()
        GitHubRefreshHint.objects.filter(enrollment=row, processed_at__isnull=True).update(processed_at=timezone.now())
    return {"active": row.active}


def pending(epoch):
    hints = GitHubRefreshHint.objects.filter(enrollment=OuterRef("pk"), processed_at__isnull=True)
    return list(enrolled(epoch).annotate(has_hints=Exists(hints)).filter(
        Q(has_hints=True) | Q(repaired_at__isnull=True) |
        Q(repaired_at__lt=timezone.now()-REPAIR_INTERVAL)).order_by(
        F("attempted_at").asc(nulls_first=True), "pk").values_list("repository__external_id", flat=True)[:4])


def scope(actor, epoch, repository_id):
    enrollment = enrolled(epoch).get(repository__external_id=repository_id)
    now = timezone.now()
    enrollment.attempted_at = now
    enrollment.save(update_fields=["attempted_at"])
    hints = list(GitHubRefreshHint.objects.filter(enrollment=enrollment, processed_at__isnull=True)
                 .order_by("pk").values("pk", "kind", "external_id", "number")[:BATCH])
    repair = enrollment.repaired_at is None or enrollment.repaired_at < now-REPAIR_INTERVAL
    full = repair or any(h["kind"] == "pull_request" for h in hints)
    base = github_work.scope(actor=actor, repository_id=repository_id) if full else {
        "id": repository_id, "name": enrollment.repository.name, "tracked": []}
    for key, kind in (("tracked", "issue"), ("tracked_pulls", "pull_request")):
        selected = {x["number"]: x["id"] for x in base.get(key, [])}
        for h in hints:
            if h["kind"] == kind:
                if h["number"] in selected and selected[h["number"]] != h["external_id"]:
                    raise ConfigurationError("Hint identity conflict.")
                selected[h["number"]] = h["external_id"]
        base[key] = [{"id": i, "number": n} for n, i in sorted(selected.items())]
    return {"scope": base, "hint_ids": [h["pk"] for h in hints], "full": full}


def finish(actor, epoch, repository_id, payload):
    """Commit source observations and acknowledge only the captured batch."""
    if type(payload) is not dict or set(payload) != {"hint_ids", "full", "document"}:
        raise ConfigurationError("Invalid hint result.")
    ids, full, doc = payload["hint_ids"], payload["full"], payload["document"]
    if (type(ids) is not list or len(ids) > BATCH or any(type(i) is not int or i <= 0 for i in ids)
            or len(set(ids)) != len(ids) or type(full) is not bool):
        raise ConfigurationError("Invalid hint batch.")
    row = enrolled(epoch).get(repository__external_id=repository_id)
    repo = row.repository
    hints = list(GitHubRefreshHint.objects.filter(enrollment=row, pk__in=ids, processed_at__isnull=True))
    if len(hints) != len(ids):
        raise ConfigurationError("Hint batch changed.")
    captured = github_work._date(doc["captured_at"])
    now = timezone.now()
    if (doc["id"] != repository_id or doc["name"] != repo.name or captured > now
            or now-captured > github_work.MAX_AGE
            or any(h.received_at > captured for h in hints)):
        raise ConfigurationError("Invalid hint capture.")
    for hint in hints:
        items = doc["issues"] if hint.kind == "issue" else doc.get("pulls", [])
        if not any(i["id"] == hint.external_id and i["number"] == hint.number for i in items):
            raise ConfigurationError("Hint identity not observed.")
    if full:
        result = github_work.reconcile(actor=actor, repository_id=repository_id, document=doc, background=True)
        row.repaired_at = captured
    else:
        if set(doc) != {"id", "name", "captured_at", "issues"} or len(doc["issues"]) > BATCH:
            raise ConfigurationError("Invalid exact capture.")
        expected = {(h.external_id, h.number) for h in hints if h.kind == "issue"}
        actual = {(i["id"], i["number"]) for i in doc["issues"]}
        if expected != actual or len(actual) != len(doc["issues"]) or any(h.kind != "issue" for h in hints):
            raise ConfigurationError("Exact capture scope changed.")
        for item in doc["issues"]:
            stamp = github_work.issue_payload(item)
            if item["repository_id"] != repository_id or stamp > captured or Issue.objects.filter(
                    repository=repo, external_id=item["id"], observed_at__gt=captured).exists():
                raise ConfigurationError("Invalid exact issue revision.")
        created, changed = github_work.apply_issues(repo, doc["issues"], captured)
        result = {"created": created, "changed": changed}
        if created or changed:
            row.repaired_at = None
    row.save(update_fields=["repaired_at"])
    GitHubRefreshHint.objects.filter(enrollment=row, pk__in=ids).update(processed_at=now, reconciled_at=now)
    return result
