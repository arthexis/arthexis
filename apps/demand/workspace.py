"""Local workstream coordination. Never reserve or dispatch a provider."""

from uuid import UUID

from django.db.models import F, Q
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.events.services import publish
from apps.governance.services import authorize, local_operation
from apps.workflows.models import ChildToken, Execution, Transition, WorkflowInstance

from .contracts import positive
from .models import (
    DemandItem, Dependency, Issue, Repository, Reservation, WorkspaceEntry,
    WorkspaceEvent, WorkspacePolicy,
)
from .services import DemandConflict, FRESHNESS_WINDOW

MAX_GRAPH_EDGES = 10000
MAX_PAGE = 50
MAX_PREREQUISITES = 100
DEFAULT_LIMIT = 3


def _policy():
    return WorkspacePolicy.objects.filter(pk=1).first()


def _claim(version):
    positive(version)
    policy, _ = WorkspacePolicy.objects.get_or_create(pk=1)
    if WorkspacePolicy.objects.filter(pk=1, version=version).update(version=F("version") + 1) != 1:
        raise DemandConflict("Workspace changed; refresh.")
    policy.refresh_from_db()
    return policy


def _event(policy, auth, operation, evidence):
    envelope = publish(
        event_type="demand.workspace.changed", producer="demand",
        payload={"sequence": policy.version, "operation": operation},
    )
    return WorkspaceEvent.objects.create(
        sequence=policy.version, operation=operation, actor_id=auth.actor_id,
        owner_epoch=auth.owner_epoch, evidence=evidence, event=envelope,
    )


def _reason(value, *, required=False):
    if type(value) is not str or len(value) > 240 or any(ord(c) < 32 for c in value):
        raise ConfigurationError("Invalid bounded reason.")
    value = value.strip()
    if required and not value:
        raise ConfigurationError("An explicit reason is required.")
    return value


def _demand(pk):
    positive(pk)
    item = DemandItem.objects.filter(pk=pk).select_related("record").first()
    if item is None:
        raise DemandConflict("Demand unavailable.")
    return item


def set_limit(*, actor, limit, expected_version, reason=""):
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ConfigurationError("Capacity must be between 1 and 100.")
    reason = _reason(reason)
    with local_operation(actor=actor, operation="workspace.capacity.configure", resource="workspace") as auth:
        policy = _claim(expected_version)
        active = Reservation.objects.filter(released_at__isnull=True).count()
        if limit < active and not reason:
            raise DemandConflict("Reducing capacity below reservations requires an override reason.")
        previous = policy.limit
        policy.limit = limit
        policy.save(update_fields=("limit",))
        _event(policy, auth, "capacity.configure", {"previous": previous, "limit": limit,
                                                  "active": active, "reason": reason})
        return policy


def select_workflow(*, actor, demand_id, workflow_id, expected_version):
    positive(workflow_id)
    with local_operation(actor=actor, operation="workspace.workflow.select", resource=f"demand:{demand_id}") as auth:
        policy = _claim(expected_version)
        item = _demand(demand_id)
        workflow = WorkflowInstance.objects.filter(pk=workflow_id, subject_id=item.record_id).first()
        if workflow is None or ChildToken.objects.filter(instance=workflow).exists() or WorkspaceEntry.objects.filter(Q(demand=item) | Q(workflow=workflow)).exists():
            raise DemandConflict("Matching unselected workflow required.")
        entry = WorkspaceEntry.objects.create(demand=item, workflow=workflow)
        _event(policy, auth, "workflow.select", {"demand_id": item.pk, "workflow_id": workflow.pk})
        return entry


def _cycle(demand_id, prerequisite_id):
    # Bound the full graph scan; refuse edits if integrity cannot be verified.
    edges = list(Dependency.objects.filter(active=True).values_list("demand_id", "prerequisite_id")[:MAX_GRAPH_EDGES + 1])
    if len(edges) > MAX_GRAPH_EDGES:
        raise DemandConflict("Dependency graph exceeds verification budget.")
    graph = {}
    for source, target in edges:
        graph.setdefault(source, []).append(target)
    pending, seen = [prerequisite_id], set()
    while pending:
        node = pending.pop()
        if node == demand_id:
            return True
        if node not in seen:
            seen.add(node)
            pending.extend(graph.get(node, ()))
    return False


def set_dependency(*, actor, demand_id, prerequisite_id, active, expected_version, reason=""):
    if type(active) is not bool:
        raise ConfigurationError("Dependency state must be boolean.")
    reason = _reason(reason, required=not active)
    with local_operation(actor=actor, operation="workspace.dependency.configure", resource=f"demand:{demand_id}") as auth:
        policy = _claim(expected_version)
        item, prerequisite = _demand(demand_id), _demand(prerequisite_id)
        edge = Dependency.objects.filter(demand=item, prerequisite=prerequisite).first()
        if active and (edge is None or not edge.active) and item.prerequisites.filter(active=True).count() >= MAX_PREREQUISITES:
            raise DemandConflict("Too many direct prerequisites.")
        if active and _cycle(item.pk, prerequisite.pk):
            raise DemandConflict("Dependency would create a cycle.")
        if edge is None:
            if not active:
                raise DemandConflict("Dependency unavailable.")
            edge = Dependency.objects.create(demand=item, prerequisite=prerequisite)
        else:
            if edge.active == active:
                raise DemandConflict("Dependency already in requested state.")
            edge.active = active
            edge.save(update_fields=("active",))
        _event(policy, auth, "dependency.configure", {
            "demand_id": item.pk, "prerequisite_id": prerequisite.pk,
            "active": active, "reason": reason,
        })
        return edge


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


def reserve(*, actor, demand_id, expected_version, command_id, override_reason=""):
    """Reserve one business slot. Only capacity may be overridden."""
    positive(demand_id)
    positive(expected_version)
    if not isinstance(command_id, UUID):
        raise ConfigurationError("Command ID must be a UUID.")
    reason = _reason(override_reason)
    from . import github_work, work_admission

    operation, resource = "workspace.reserve", f"demand:{demand_id}"
    auth = authorize(actor=actor, operation=operation, resource=resource)

    def fingerprint(authority):
        return digest({"demand": demand_id, "version": expected_version,
                       "reason": reason, "actor": authority.actor_id, "epoch": authority.owner_epoch})

    def replay(authority):
        prior = Reservation.objects.filter(command_id=command_id).first()
        if prior is not None and prior.request_digest != fingerprint(authority):
            raise DemandConflict("Command ID reused for different intent.")
        return prior

    # A durable receipt is historical evidence, not a fresh work admission.
    if replay(auth) is not None:
        with local_operation(actor=actor, operation=operation, resource=resource) as current_auth:
            prior = replay(current_auth)
            if prior is not None:
                return prior
    scope = work_admission.demand_scope(demand_id)
    key = f"reserve:{command_id}"
    github_work.prepare(actor=actor, repository_ids=scope, key=key)
    with local_operation(actor=actor, operation=operation, resource=resource) as auth:
        prior = replay(auth)
        if prior is not None:
            return prior
        if work_admission.demand_scope(demand_id) != scope:
            raise DemandConflict("Reservation work scope changed; refresh.")
        work = github_work.evidence(scope, key=key)
        policy = _claim(expected_version)
        item = _demand(demand_id)
        entry = WorkspaceEntry.objects.filter(demand=item).select_related("workflow").first()
        if item.kind != "request" or _blockers(item, entry.workflow if entry else None):
            raise DemandConflict("Request is not procedurally ready.")
        if Reservation.objects.filter(demand=item, released_at__isnull=True).exists():
            raise DemandConflict("Request already reserved.")
        active = Reservation.objects.filter(released_at__isnull=True).count()
        if active >= policy.limit and not reason:
            raise DemandConflict("Procedural capacity exhausted.")
        reservation = Reservation.objects.create(
            demand=item, command_id=command_id, request_digest=fingerprint(auth),
            override_reason=reason, owner_epoch=auth.owner_epoch,
        )
        _event(policy, auth, "reservation.acquire", {
            "reservation_id": reservation.pk, "demand_id": item.pk,
            "active_before": active, "limit": policy.limit, "override_reason": reason,
            **({"github_work": work} if work else {}),
        })
        return reservation


def release(*, actor, reservation_id, expected_version, reason):
    """Release a procedural slot, never cancel or reconcile external work."""
    positive(reservation_id)
    reason = _reason(reason, required=True)
    with local_operation(actor=actor, operation="workspace.release", resource=f"reservation:{reservation_id}") as auth:
        policy = _claim(expected_version)
        reservation = Reservation.objects.filter(pk=reservation_id, released_at__isnull=True).first()
        if reservation is None:
            raise DemandConflict("Active reservation unavailable.")
        reservation.released_at = timezone.now()
        reservation.save(update_fields=("released_at",))
        _event(policy, auth, "reservation.release", {"reservation_id": reservation.pk,
                                                    "demand_id": reservation.demand_id, "reason": reason})
        return reservation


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
