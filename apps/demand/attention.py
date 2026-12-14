"""Small, owner-only attention queue from recorded local workspace evidence."""

from django.db.models import Case, Exists, F, IntegerField, OuterRef, Q, Value, When
from django.utils import timezone

from apps.governance.services import local_operation
from apps.workflows.models import Execution, Transition

from .models import DemandItem, Issue
from .services import FRESHNESS_WINDOW

ATTENTION_LIMIT = 5

_REASONS = {
    1: ("Blocked", "The current workflow has a recorded failure."),
    2: ("Verification pending", "An execution’s delivery is unresolved. Review its evidence."),
    3: ("Evidence unavailable", "The current workflow transition could not be verified."),
    4: ("Stale or unknown evidence", "A linked issue or its repository observation is not current."),
}


def overview_attention(*, actor):
    """Rank actionable evidence before taking a bounded slice of the workspace."""
    with local_operation(actor=actor, operation="workspace.dashboard", resource="workspace"):
        cutoff = timezone.now() - FRESHNESS_WINDOW
        workflow = "workspaceentry__workflow"
        current_transition = Transition.objects.filter(
            instance_id=OuterRef(f"{workflow}_id"),
            revision_id=OuterRef(f"{workflow}__revision_id"),
            sequence=OuterRef(f"{workflow}__version"),
            subject_version=OuterRef("record__version"),
            target_step=OuterRef(f"{workflow}__step"),
            status=OuterRef(f"{workflow}__status"),
        )
        uncertain_delivery = Execution.objects.filter(
            intent__instance_id=OuterRef(f"{workflow}_id"),
            intent__workflow_version=OuterRef(f"{workflow}__version"),
            state="uncertain",
        )
        stale_issue = Issue.objects.filter(issuelink__demand_id=OuterRef("pk")).filter(
            Q(observed_at__lt=cutoff) | Q(conflict=True) | Q(repository__enabled=False)
            | ~Q(repository__status="complete") | Q(repository__observed_at__isnull=True)
            | Q(repository__observed_at__lt=cutoff) | ~Q(poll_generation=F("repository__poll_generation"))
        )
        rows = (DemandItem.objects.filter(kind="request")
                .exclude(**{f"{workflow}__status__in": ("success", "cancelled")})
                .annotate(current_transition=Exists(current_transition),
                          uncertain_delivery=Exists(uncertain_delivery),
                          stale_issue=Exists(stale_issue))
                .annotate(rank=Case(
                    When(Q(current_transition=True, **{f"{workflow}__status": "failure"}), then=Value(1)),
                    When(uncertain_delivery=True, then=Value(2)),
                    When(Q(current_transition=False, **{f"{workflow}_id__isnull": False}), then=Value(3)),
                    When(stale_issue=True, then=Value(4)),
                    default=Value(0), output_field=IntegerField(),
                ))
                .filter(rank__gt=0)
                .order_by("rank", "-pk")
                .values("id", "record__values__title", f"{workflow}_id", "rank")[:ATTENTION_LIMIT])
        result = []
        for row in rows:
            title = row["record__values__title"]
            status, reason = _REASONS[row["rank"]]
            result.append({
                "id": row["id"],
                "title": title.strip() if isinstance(title, str) and title.strip() else f"Request #{row['id']}",
                "workflow_id": row[f"{workflow}_id"],
                "status": status,
                "reason": reason,
            })
        return result
