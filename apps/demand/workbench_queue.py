"""Bounded Workbench work discovery; projection only, never native admission."""
from datetime import timedelta

from django.db.models import Exists, OuterRef, Q, Subquery
from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.governance.services import GovernanceConflict, local_operation

from . import attention, drives, issue_drive_source, portfolio_candidates
from .models import (
    DriveAttempt, Issue, IssueDriveBinding, IssueDriveSourceRequest, PortfolioPolicy,
    PortfolioSnapshot, ProductComponent, ProductRevision, PullRequest, Repository,
    RepositoryRetirement, StrategicRevision,
)

LIMIT = 8
DISCOVERY_AGE = timedelta(hours=24)
RECENT_AGE = timedelta(days=30)

_ACTIONS = {
    "prepare_next_handoff": "Continuation available for review",
    "inspect_existing_work": "Inspect existing handoff",
    "resolve_blockers": "Reported blockers need review",
    "review_checkpoint": "Review checkpoint",
    "review_changed_context": "Review changed or stale context",
    "review_expired_handoff": "Review expired handoff",
    "review_abandoned_handoff": "Review abandoned handoff",
    "reconcile_existing_effect": "Reconcile existing effect",
    "reconcile_native_deployment": "Reconcile deployment",
    "verify_native_merge_admission": "Review native merge admission",
    "verify_runtime_activation": "Verify runtime activation",
    "review_acceptance": "Review acceptance",
    "verify_dependencies": "Verify dependencies",
    "refresh_or_review_evidence": "Refresh or review evidence",
    "review_native_failure": "Review recorded native failure",
    "review_new_manifest": "Review changed release manifest",
}


def _active_repositories():
    newest = ProductRevision.objects.filter(product_id=OuterRef("product_id")).order_by("-number")
    products = ProductRevision.objects.filter(
        pk=Subquery(newest.values("pk")[:1]), lifecycle__in=("active", "maintenance"))
    components = ProductComponent.objects.filter(revision_id__in=products.values("pk"))
    return Repository.objects.filter(
        pk__in=components.values("repository_id"), provider="github-inventory-v1",
        enabled=False, status="inventory-only",
    ).exclude(pk__in=RepositoryRetirement.objects.values("repository_id"))


def _native(row, kind):
    try:
        name, number = issue_drive_source.identity(f"{row.repository.name}#{row.number}")
    except ConfigurationError:
        return None
    is_issue = kind == "issue"
    return {
        "kind": kind, "repository": name, "number": number,
        "title": row.title if is_issue else f"Pull request #{number}",
        "url": f"https://github.com/{name}/{'issues' if is_issue else 'pull'}/{number}",
        "locator": f"{name}#{number}" if is_issue else "",
        "observed_at": row.observed_at if is_issue else row.live_observed_at,
        "updated_at": row.remote_updated_at if is_issue else row.live_projection.get("updated_at"),
    }


def _ongoing(actor, epoch, repositories):
    latest = DriveAttempt.objects.filter(drive_id=OuterRef("drive_id")).order_by("-sequence")
    story = StrategicRevision.objects.filter(item_id=OuterRef("drive__story_id")).order_by("-number")
    product = ProductRevision.objects.filter(product_id=OuterRef("drive__product_id")).order_by("-number")
    source = IssueDriveBinding.objects.filter(
        story_revision__item_id=OuterRef("drive__story_id")).order_by("-pk")
    rows = (DriveAttempt.objects.filter(pk=Subquery(latest.values("pk")[:1]),
        owner_epoch=epoch, drive__workflow__status="active")
        .annotate(story_lifecycle=Subquery(story.values("lifecycle")[:1]),
                  current_product_lifecycle=Subquery(product.values("lifecycle")[:1]),
                  source_repo=Subquery(source.values("source__repository_id")[:1]),
                  source_number=Subquery(source.values("source__number")[:1]),
                  source_name=Subquery(source.values("source__repository__name")[:1]))
        .exclude(story_lifecycle="archived")
        .filter(current_product_lifecycle__in=("active", "maintenance"))
        .annotate(closed_source=Exists(Issue.objects.filter(
            repository_id=OuterRef("source_repo"), number=OuterRef("source_number"),
            provider="github-inventory-v1", state="closed", conflict=False)),
            closed_lookup=Exists(IssueDriveSourceRequest.objects.filter(
                repository_id=OuterRef("source_repo"), number=OuterRef("source_number"),
                owner_epoch=epoch, status__in=("closed", "missing"))))
        .filter(closed_source=False, closed_lookup=False)
        .exclude(abandonment__isnull=False)
        .exclude(checkpoint__report__next_action="stop")
        .select_related("story_revision", "product_revision", "drive")
        .order_by("-created_at", "-pk"))
    # A native source belonging to excluded or retired inventory is not ongoing
    # discovery work. Non-GitHub Drives still use their canonical workflow.
    rows = rows.filter(Q(source_repo__isnull=True) | Q(source_repo__in=repositories.values("pk")))
    result = []
    for attempt in rows[:LIMIT]:
        try:
            view = drives.inspect(actor=actor, drive_id=attempt.drive.key)
        except (ConfigurationError, GovernanceConflict):
            view = None
        action = view["continuation"]["action"] if view and view.get("continuation") else ""
        if action == "stop":
            continue
        result.append({
            "title": attempt.story_revision.title, "product": attempt.product_revision.name,
            "drive_id": str(attempt.drive.key), "sequence": attempt.sequence,
            "reason": _ACTIONS.get(action, "Inspect recorded Drive evidence"),
            "source_name": attempt.source_name, "source_number": attempt.source_number,
            "locator": f"{attempt.source_name}#{attempt.source_number}" if attempt.source_name else "",
            "checkpoint": view["checkpoint"]["state"] if view and view["checkpoint"] else "",
            "context_current": bool(view and view["context_current"]),
            "handoff_expired": bool(view and view["handoff_expired"]),
            "chat_status": "unknown",
        })
    return result


def overview(*, actor):
    """Rank only reviewed policy suggestions; distinguish recency from priority."""
    with local_operation(actor=actor, operation="workspace.dashboard", resource="workspace") as auth:
        now = timezone.now()
        repositories = _active_repositories()
        issues = Issue.objects.filter(repository__in=repositories, provider="github-inventory-v1",
            state="open", conflict=False, observed_at__gte=now-DISCOVERY_AGE, observed_at__lte=now)
        pulls = PullRequest.objects.filter(repository__in=repositories, live_projection__state="open",
            conflict=False, live_observed_at__gte=now-DISCOVERY_AGE, live_observed_at__lte=now)
        ongoing = _ongoing(actor, auth.owner_epoch, repositories)
        ongoing_sources = {(d["source_name"], d["source_number"]) for d in ongoing}
        priority = []
        snapshot = PortfolioSnapshot.objects.filter(owner_epoch=auth.owner_epoch).order_by("-number").first()
        policy = PortfolioPolicy.objects.filter(owner_epoch=auth.owner_epoch).order_by("-number").first()
        priority_status = "No reviewed current-policy portfolio snapshot available."
        if snapshot and policy and snapshot.policy_id == policy.pk:
            try:
                ranked = portfolio_candidates.candidates(actor=actor, snapshot_id=snapshot.pk, limit=20)
                for item in ranked["items"]:
                    if not item["mandatory"] and item["score_bp"] is None:
                        continue
                    query = issues if item["kind"] == "issue" else pulls
                    row = query.select_related("repository").filter(pk=item["native_id"],
                        repository_id=item["repository_id"]).first()
                    if row is None or (row.repository.name, row.number) in ongoing_sources:
                        continue
                    entry = _native(row, item["kind"])
                    if entry:
                        priority.append({**entry, "mandatory": item["mandatory"],
                            "score_bp": item["score_bp"], "advisory_action": item["action"].replace("_", " ")})
                    if len(priority) >= LIMIT:
                        break
                priority_status = "Historical portfolio suggestions; exact readiness must be reviewed."
            except (ConfigurationError, GovernanceConflict):
                priority_status = "Reviewed portfolio evidence unavailable."
        ranked_keys = {(r["kind"], r["repository"], r["number"]) for r in priority}
        recent_issues = []
        for row in issues.filter(remote_updated_at__gte=now-RECENT_AGE).select_related(
                "repository").order_by("-remote_updated_at", "-pk")[:LIMIT * 3]:
            entry = _native(row, "issue")
            if (entry and (entry["repository"], entry["number"]) not in ongoing_sources
                    and ("issue", entry["repository"], entry["number"]) not in ranked_keys):
                recent_issues.append(entry)
            if len(recent_issues) >= LIMIT:
                break
        recent_pulls = []
        for row in pulls.select_related("repository").order_by("-live_projection__updated_at", "-pk")[:LIMIT * 2]:
            entry = _native(row, "pull")
            if entry and ("pull", entry["repository"], entry["number"]) not in ranked_keys:
                recent_pulls.append(entry)
            if len(recent_pulls) >= LIMIT:
                break
        local_attention = attention.overview_attention(actor=actor)
        return {"ongoing": ongoing, "priority": priority, "priority_status": priority_status,
                "priority_date": snapshot.created_at if priority else None,
                "issues": recent_issues, "pulls": recent_pulls,
                "repository_count": repositories.count(),
                "attention": [item for item in local_attention if item["status"] != "Stale or unknown evidence"],
                "stale_attention": [item for item in local_attention if item["status"] == "Stale or unknown evidence"]}
