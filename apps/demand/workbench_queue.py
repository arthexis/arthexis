"""Bounded Workbench work discovery; projection only, never native admission."""
from datetime import timedelta

from django.core.paginator import Paginator
from django.db.models import Exists, OuterRef, Q, Subquery
from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.governance.services import GovernanceConflict, local_operation

from . import attention, drives, github_work, issue_drive_source, portfolio_candidates, workbench_delivery
from .models import (
    DriveAttempt, Issue, IssueDriveBinding, IssueDriveSource, IssueDriveSourceRequest, PortfolioPolicy,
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


def _admitted_repositories():
    return Repository.objects.filter(provider=github_work.PROVIDER, enabled=False,
        status="inventory-only").exclude(pk__in=RepositoryRetirement.objects.values("repository_id"))


def _active_repositories():
    newest = ProductRevision.objects.filter(product_id=OuterRef("product_id")).order_by("-number")
    products = ProductRevision.objects.filter(
        pk=Subquery(newest.values("pk")[:1]), lifecycle__in=("active", "maintenance"))
    components = ProductComponent.objects.filter(revision_id__in=products.values("pk"))
    return _admitted_repositories().filter(pk__in=components.values("repository_id"))


def open_pulls(now):
    """One discovery and action scope; a direct URL cannot broaden it."""
    return PullRequest.objects.filter(repository__in=_active_repositories(),
        live_projection__state="open", conflict=False,
        live_observed_at__range=(now-DISCOVERY_AGE, now))


def _native(row, kind):
    try:
        name, number = issue_drive_source.identity(f"{row.repository.name}#{row.number}")
    except ConfigurationError:
        return None
    is_issue = kind == "issue"
    return {
        "kind": kind, "repository": name, "number": number,
        "native_id": row.pk, "repository_id": row.repository.external_id,
        "external_id": row.external_id,
        "projection": None if is_issue else row.live_projection,
        "title": row.title if is_issue else f"Pull request #{number}",
        "url": f"https://github.com/{name}/{'issues' if is_issue else 'pull'}/{number}",
        "locator": f"{name}#{number}" if is_issue else "",
        "observed_at": row.observed_at if is_issue else row.live_observed_at,
        "updated_at": row.remote_updated_at if is_issue else row.live_projection.get("updated_at"),
    }


def _ongoing_rows(epoch, now):
    latest = DriveAttempt.objects.filter(drive_id=OuterRef("drive_id")).order_by("-sequence")
    story = StrategicRevision.objects.filter(item_id=OuterRef("drive__story_id")).order_by("-number")
    product = ProductRevision.objects.filter(product_id=OuterRef("drive__product_id")).order_by("-number")
    source = IssueDriveBinding.objects.filter(
        story_revision__item_id=OuterRef("drive__story_id"), owner_epoch=epoch).order_by("-pk")
    bulk = Issue.objects.filter(repository_id=OuterRef("source_repo"), number=OuterRef("source_number"),
                                provider=github_work.PROVIDER)
    exact = IssueDriveSourceRequest.objects.filter(repository_id=OuterRef("source_repo"),
                                                  number=OuterRef("source_number"), owner_epoch=epoch)
    # An exact-source refresh clears the mutable request's source and status.
    # Preserve the last immutable closure while it is pending.
    latest_source = IssueDriveSource.objects.filter(repository_id=OuterRef("repository_id"),
        number=OuterRef("number"), owner_epoch=epoch).order_by("-pk")
    closed_history = IssueDriveSource.objects.filter(repository_id=OuterRef("source_repo"),
        number=OuterRef("source_number"), owner_epoch=epoch, document__state="closed",
        pk=Subquery(latest_source.values("pk")[:1]))
    fresh_bulk = bulk.filter(observed_at__range=(now-github_work.MAX_AGE, now))
    fresh_exact = exact.filter(captured_at__range=(now-github_work.MAX_AGE, now))
    rows = (DriveAttempt.objects.filter(pk=Subquery(latest.values("pk")[:1]),
        owner_epoch=epoch, drive__workflow__status="active")
        .annotate(story_lifecycle=Subquery(story.values("lifecycle")[:1]),
                  current_product_lifecycle=Subquery(product.values("lifecycle")[:1]),
                  source_repo=Subquery(source.values("source__repository_id")[:1]),
                  source_number=Subquery(source.values("source__number")[:1]),
                  source_name=Subquery(source.values("source__repository__name")[:1]))
        .exclude(story_lifecycle="archived")
        .filter(current_product_lifecycle__in=("planned", "active", "maintenance"))
        .annotate(
            bulk_closed=Exists(fresh_bulk.filter(state="closed", conflict=False)),
            bulk_open=Exists(fresh_bulk.filter(state="open", conflict=False)),
            bulk_uncertain=Exists(fresh_bulk.filter(Q(conflict=True) | ~Q(state="closed"))),
            exact_closed=Exists(fresh_exact.filter(status__in=("closed", "missing"))),
            exact_open=Exists(fresh_exact.filter(status="open")),
            exact_pending=Exists(exact.filter(status="pending",
                requested_at__range=(now-github_work.MAX_AGE, now))),
            recorded_closed=Exists(bulk.filter(state="closed")),
            recorded_exact_closed=Exists(exact.filter(status__in=("closed", "missing"))),
            recorded_history_closed=Exists(closed_history))
        # Only current, uncontradicted closure may remove ongoing work. A stale
        # closure, a fresh disagreement or an explicit refresh remains reviewable.
        .exclude((Q(bulk_closed=True) | Q(exact_closed=True)) & Q(bulk_uncertain=False)
                 & Q(exact_open=False) & Q(exact_pending=False))
        .exclude(abandonment__isnull=False)
        .exclude(checkpoint__report__next_action="stop")
        .select_related("story_revision", "product_revision", "drive")
        .order_by("-created_at", "-pk"))
    # Explicitly prepared ongoing work can belong to a planned product. It
    # need not qualify for NEW discovery, but a retired source is not active work.
    return rows.filter(Q(source_repo__isnull=True) |
                       Q(source_repo__in=_admitted_repositories().values("pk")))


def _closure_only():
    """A recorded closure without a current affirmative open observation needs review, not continuation."""
    return (Q(recorded_closed=True) | Q(recorded_exact_closed=True) | Q(recorded_history_closed=True)) & Q(bulk_open=False, exact_open=False)


def _ongoing(actor, rows):
    result = []
    for attempt in rows:
        try:
            view = drives.inspect(actor=actor, drive_id=attempt.drive.key)
        except (ConfigurationError, GovernanceConflict):
            view = None
        action = view["continuation"]["action"] if view and view.get("continuation") else ""
        if action == "stop":
            continue
        closure_review = attempt.recorded_closed or attempt.recorded_exact_closed or attempt.recorded_history_closed
        closure_only = closure_review and not (attempt.bulk_open or attempt.exact_open)
        reason = ("Recorded closure — review before treating as ongoing" if closure_only
                  else "Review stale or conflicting issue closure evidence" if closure_review
                  else _ACTIONS.get(action, "Inspect recorded Drive evidence"))
        result.append({
            "title": attempt.story_revision.title, "product": attempt.product_revision.name,
            "drive_id": str(attempt.drive.key), "sequence": attempt.sequence,
            "reason": reason,
            "story_revision_id": attempt.story_revision_id,
            "product_lifecycle": attempt.current_product_lifecycle,
            "closure_review": closure_review,
            "closure_only": closure_only,
            "source_name": attempt.source_name, "source_number": attempt.source_number,
            "locator": f"{attempt.source_name}#{attempt.source_number}" if attempt.source_name else "",
            "checkpoint": view["checkpoint"]["state"] if view and view["checkpoint"] else "",
            "context_current": bool(view and view["context_current"]),
            "handoff_expired": bool(view and view["handoff_expired"]),
            "chat_status": "unknown",
        })
    return result


def ongoing_page(*, actor, page=1, closure_review=False):
    """Read-only paginated view, separating recorded closures from ongoing work."""
    with local_operation(actor=actor, operation="workspace.dashboard", resource="workspace") as auth:
        rows = _ongoing_rows(auth.owner_epoch, timezone.now())
        rows = rows.filter(_closure_only()) if closure_review else rows.exclude(_closure_only())
        paginator = Paginator(rows, 20)
        result = paginator.get_page(page)
        result.object_list = _ongoing(actor, result.object_list)
        return result


def overview(*, actor):
    """Rank only reviewed policy suggestions; distinguish recency from priority."""
    with local_operation(actor=actor, operation="workspace.dashboard", resource="workspace") as auth:
        now = timezone.now()
        repositories = _active_repositories()
        issues = Issue.objects.filter(repository__in=repositories, provider="github-inventory-v1",
            state="open", conflict=False, observed_at__gte=now-DISCOVERY_AGE, observed_at__lte=now)
        pulls = open_pulls(now)
        all_rows = _ongoing_rows(auth.owner_epoch, now)
        ongoing_rows = all_rows.exclude(_closure_only())
        closure_rows = all_rows.filter(_closure_only())
        ongoing = _ongoing(actor, ongoing_rows[:LIMIT])
        ongoing_total = ongoing_rows.count()
        closure_review = _ongoing(actor, closure_rows[:LIMIT])
        closure_total = closure_rows.count()
        # Deduplicate against both populations, not just the visible ongoing
        # rows. A historical closure requires source review, not a new Drive.
        ongoing_sources = IssueDriveBinding.objects.filter(
            owner_epoch=auth.owner_epoch, source__repository_id=OuterRef("repository_id"),
            source__number=OuterRef("number"),
            story_revision__item_id__in=Subquery(all_rows.values("drive__story_id")))
        issues = issues.annotate(in_drive=Exists(ongoing_sources)).filter(in_drive=False)
        priority = []
        snapshot = PortfolioSnapshot.objects.filter(owner_epoch=auth.owner_epoch).order_by("-number").first()
        policy = PortfolioPolicy.objects.filter(owner_epoch=auth.owner_epoch).order_by("-number").first()
        priority_status = "No reviewed current-policy portfolio snapshot available."
        if snapshot and policy and snapshot.policy_id == policy.pk:
            try:
                ranked = portfolio_candidates.candidates(actor=actor, snapshot_id=snapshot.pk, limit=LIMIT,
                    native_scope={"issue": issues, "pull": pulls})
                for item in ranked["items"]:
                    if not item["mandatory"] and item["score_bp"] is None:
                        continue
                    query = issues if item["kind"] == "issue" else pulls
                    row = query.select_related("repository").filter(pk=item["native_id"],
                        repository_id=item["repository_id"]).first()
                    if row is None:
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
            if entry and ("issue", entry["repository"], entry["number"]) not in ranked_keys:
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
        delivery = workbench_delivery.overview(epoch=auth.owner_epoch, now=now,
            ongoing=ongoing, pulls=[item for item in priority if item["kind"] == "pull"] + recent_pulls)
        local_attention = attention.overview_attention(actor=actor)
        return {"ongoing": ongoing, "ongoing_total": ongoing_total,
                "closure_review": closure_review, "closure_total": closure_total,
                **delivery, "priority": priority, "priority_status": priority_status,
                "priority_date": snapshot.created_at if priority else None,
                "issues": recent_issues, "pulls": recent_pulls,
                "repository_count": repositories.count(),
                "attention": [item for item in local_attention if item["status"] != "Stale or unknown evidence"],
                "stale_attention": [item for item in local_attention if item["status"] == "Stale or unknown evidence"]}
