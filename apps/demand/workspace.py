"""Workspace projections and prerequisite checks for live dispatch."""

from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.governance.services import local_operation
from apps.workflows.models import Execution, Transition, WorkflowInstance

from .contracts import positive
from .models import (
    DemandItem, Dependency, Issue, Repository, Reservation, WorkspaceEntry,
    WorkspacePolicy,
)
from .services import FRESHNESS_WINDOW

MAX_GRAPH_EDGES = 10000
MAX_PAGE = 50
MAX_PREREQUISITES = 100
DEFAULT_LIMIT = 3


def _policy():
    return WorkspacePolicy.objects.filter(pk=1).first()


def _completion(item):
    """Verify current successful evidence throughout the prerequisite closure."""
    pending, seen = [item.pk], set()
    while pending:
        pk = pending.pop()
        if pk in seen:
            continue
        seen.add(pk)
        if len(seen) > MAX_GRAPH_EDGES:
            return False
        entry = WorkspaceEntry.objects.filter(demand_id=pk).select_related(
            "workflow", "demand__record",
        ).first()
        if entry is None:
            return False
        workflow = entry.workflow
        if workflow.status != "success" or not Transition.objects.filter(
            instance=workflow, sequence=workflow.version, status="success",
            subject_version=entry.demand.record.version,
        ).exists():
            return False
        if workflow.revision.graph.get("schema_version") == 2:
            from apps.workflows.live import projection

            try:
                projection(workflow)
            except ConfigurationError:
                return False
        targets = list(Dependency.objects.filter(demand_id=pk, active=True).values_list(
            "prerequisite_id", flat=True,
        )[:MAX_PREREQUISITES + 1])
        if len(targets) > MAX_PREREQUISITES:
            return False
        pending.extend(targets)
    return True


def _blockers(item, workflow):
    blockers = []
    if workflow is None:
        blockers.append("workflow-not-selected")
    elif workflow.status != "active":
        blockers.append("workflow-not-active")
    elif Execution.objects.filter(intent__instance=workflow, intent__workflow_version=workflow.version,
                                  state__in=("dispatching", "uncertain", "accepted", "running")).exists():
        blockers.append("possible-delivery-unresolved")
    elif Execution.objects.filter(intent__instance__parent_token__group__parent=workflow,
                                  state__in=("dispatching", "uncertain", "accepted", "running")).exists():
        blockers.append("possible-delivery-unresolved")
    dependencies = list(item.prerequisites.filter(active=True).select_related("prerequisite__record")[:MAX_PREREQUISITES + 1])
    if len(dependencies) > MAX_PREREQUISITES:
        blockers.append("dependency-budget-exceeded")
    else:
        for edge in dependencies:
            if not _completion(edge.prerequisite):
                blockers.append(f"prerequisite:{edge.prerequisite_id}")
    return blockers


def _bounds(cursor, limit):
    if type(cursor) is not int or not 0 <= cursor <= 2**53 - 1 or type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise ConfigurationError("Invalid workspace page bounds.")


def _stale(issue, cutoff):
    repo = issue.repository
    return (not repo.enabled or repo.status != "complete" or issue.conflict
            or issue.poll_generation != repo.poll_generation or issue.observed_at < cutoff
            or repo.observed_at is None or repo.observed_at < cutoff)


def _repository_rows(repos, cutoff):
    return [{"id": repo.pk, "external_id": repo.external_id, "name": repo.name,
                              "status": repo.status, "stale": not repo.enabled or repo.status != "complete"
                              or repo.observed_at is None or repo.observed_at < cutoff}
                             for repo in repos]


def repository_preview(*, actor, limit=5):
    """Read bounded catalog evidence without evaluating demand or capacity."""
    _bounds(0, limit)
    with local_operation(actor=actor, operation="workspace.dashboard", resource="workspace"):
        repos = Repository.objects.order_by("pk")[:limit]
        return {"repositories": _repository_rows(repos, timezone.now() - FRESHNESS_WINDOW)}


def dashboard(*, actor, after_id=0, repository_after_id=0, limit=25, repository_id=None):
    """Owner-scoped bounded read model. No inferred completion or admission."""
    _bounds(after_id, limit)
    _bounds(repository_after_id, limit)
    if repository_id is not None:
        positive(repository_id)
    with local_operation(actor=actor, operation="workspace.dashboard", resource="workspace"):
        policy = _policy()
        capacity = policy.limit if policy else DEFAULT_LIMIT
        active = Reservation.objects.filter(released_at__isnull=True).count()
        cutoff = timezone.now() - FRESHNESS_WINDOW
        query = DemandItem.objects.filter(pk__gt=after_id).select_related("record")
        if repository_id is not None:
            query = query.filter(issue_links__issue__repository_id=repository_id).distinct()
        items = list(query.order_by("pk")[:limit + 1])
        repos = list(Repository.objects.filter(pk__gt=repository_after_id).order_by("pk")[:limit + 1])
        rows = []
        for item in items[:limit]:
            entry = WorkspaceEntry.objects.filter(demand=item).select_related(
                "workflow__revision__definition",
            ).first()
            workflow = entry.workflow if entry else None
            blockers = _blockers(item, workflow)
            reservation = Reservation.objects.filter(demand=item, released_at__isnull=True).first()
            linked = Issue.objects.filter(issuelink__demand=item).select_related("repository").order_by("pk")
            issues = list(linked[:MAX_PAGE + 1])
            history = [] if workflow is None else list(Transition.objects.filter(instance=workflow).values(
                "sequence", "target_step", "outcome", "status",
            ).order_by("sequence")[:128])
            title = item.record.values.get("title")
            rows.append({
                "id": item.pk, "kind": item.kind, "record_id": item.record_id,
                "title": title.strip() if isinstance(title, str) else "",
                "workflow_definition": workflow.revision.definition.key if workflow else None,
                "workflow_id": workflow.pk if workflow else None, "step": workflow.step if workflow else None,
                "workflow_candidates": [] if workflow else list(WorkflowInstance.objects.filter(subject_id=item.record_id, parent_token__isnull=True).order_by("pk").values_list("pk", flat=True)[:MAX_PAGE]),
                "workflow_status": workflow.status if workflow else "unselected",
                "milestones": history, "complete": _completion(item), "blockers": blockers,
                "prerequisite_ids": list(item.prerequisites.filter(active=True).order_by("prerequisite_id").values_list("prerequisite_id", flat=True)[:MAX_PREREQUISITES]),
                "reservation_id": reservation.pk if reservation else None,
                "ready": item.kind == "request" and not blockers and reservation is None and active < capacity,
                "issues": [{"id": issue.pk, "repository": issue.repository.name,
                            "number": issue.number, "title": issue.title, "stale": _stale(issue, cutoff)}
                           for issue in issues[:MAX_PAGE]],
                "more_issues": len(issues) > MAX_PAGE,
            })
        return {
            "version": policy.version if policy else 1, "limit": capacity, "reserved": active,
            "available": max(0, capacity - active), "over_capacity": max(0, active - capacity),
            "provider_admission": False, "demands": rows,
            "next_cursor": items[limit - 1].pk if len(items) > limit else None,
            "repositories": _repository_rows(repos[:limit], cutoff),
            "repository_next_cursor": repos[limit - 1].pk if len(repos) > limit else None,
        }
