"""Read-only workflow diagram and durable, scoped browser projection."""

import hashlib
import json

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, OuterRef, Subquery

from apps.configuration.codec import digest
from apps.governance.services import authorize

from .definitions import WorkflowConflict, positive
from .graph import MAX_STEPS, status_for, validate_graph
from .models import Execution, ExecutionEvent, WorkflowInstance

MAX_SNAPSHOT_BYTES = 256 * 1024


def diagram(graph):
    """Deterministic layered layout of the validated sequential DAG."""
    steps = graph["steps"]
    if graph.get("schema_version") == 2:
        steps = {key: ({**node, "edges": {"joined": {"target": node["join"]}}}
                       if node["kind"] == "fork" else node) for key, node in steps.items()}
    ranks = {graph["start"]: 0}
    # A topological relaxation is bounded by the published graph size.
    for _ in range(len(steps)):
        changed = False
        for source in sorted(steps):
            if source not in ranks:
                continue
            for edge in steps[source].get("edges", {}).values():
                target = edge["target"]
                rank = ranks[source] + 1
                if rank > ranks.get(target, -1):
                    ranks[target] = rank
                    changed = True
        if not changed:
            break
    if len(ranks) != len(steps) or max(ranks.values()) >= len(steps):
        raise WorkflowConflict("Workflow layout unavailable.")
    rows = {}
    nodes = []
    for key in sorted(steps, key=lambda key: (ranks[key], key)):
        rank = ranks[key]
        row = rows.get(rank, 0)
        rows[rank] = row + 1
        nodes.append({"id": key, "kind": steps[key]["kind"], "rank": rank,
                      "row": row, "result": steps[key].get("result")})
    edges = [
        {"source": source, "target": edge["target"], "outcome": outcome,
         "guarded": "guard" in edge}
        for source in sorted(steps)
        for outcome, edge in sorted(steps[source].get("edges", {}).items())
    ]
    return {"nodes": nodes, "edges": edges}


def _transitions(instance, graph):
    history = list(instance.transitions.order_by("sequence").values(
        "sequence", "revision_id", "source_step", "target_step", "outcome",
        "status", "subject_version",
    )[:MAX_STEPS + 1])
    if len(history) != instance.version or not 1 <= len(history) <= MAX_STEPS:
        raise WorkflowConflict("Workflow transition evidence incomplete.")
    previous = ""
    for index, row in enumerate(history, start=1):
        target = row["target_step"]
        if (
            row["sequence"] != index or row["revision_id"] != instance.revision_id
            or row["source_step"] != previous or target not in graph["steps"]
            or (row["outcome"] != "@cancel" and row["status"] != status_for(graph, target))
        ):
            raise WorkflowConflict("Workflow transition evidence conflicts.")
        if index == 1:
            if target != graph["start"] or row["outcome"] != "start" or row["status"] != status_for(graph, target):
                raise WorkflowConflict("Workflow start evidence conflicts.")
        elif row["outcome"] == "@cancel":
            from .models import ChildToken

            if (index != len(history) or target != previous or row["status"] != "cancelled"
                    or not ChildToken.objects.filter(instance=instance).exists()):
                raise WorkflowConflict("Child cancellation evidence conflicts.")
        else:
            edge = graph["steps"][previous].get("edges", {}).get(row["outcome"])
            if edge is None or edge["target"] != target:
                raise WorkflowConflict("Workflow route evidence conflicts.")
        previous = target
    if previous != instance.step or history[-1]["status"] != instance.status:
        raise WorkflowConflict("Workflow state differs from its ledger.")
    return history


def _executions(instance):
    tail = ExecutionEvent.objects.filter(execution_id=OuterRef("pk")).order_by("-sequence")
    items = list(Execution.objects.filter(intent__instance=instance).annotate(
        ledger_count=Count("history"),
        ledger_sequence=Subquery(tail.values("sequence")[:1]),
        ledger_state=Subquery(tail.values("state")[:1]),
    ).order_by("intent__workflow_version").values(
        "id", "intent__workflow_version", "version", "state", "ledger_sequence", "ledger_state", "ledger_count",
    )[:MAX_STEPS + 1])
    if len(items) > MAX_STEPS:
        raise WorkflowConflict("Execution projection exceeds workflow budget.")
    results = []
    for item in items:
        if (
            item["ledger_sequence"] != item["version"] or item["ledger_state"] != item["state"]
            or item["ledger_count"] != item["version"] or item["version"] < 1
            or not 1 <= item["intent__workflow_version"] <= instance.version
        ):
            raise WorkflowConflict("Execution state differs from its ledger.")
        results.append({"id": item["id"], "occurrence": item["intent__workflow_version"],
                        "sequence": item["version"], "state": item["state"]})
    return results


def snapshot(*, actor, instance_id, expected_epoch=None):
    """Read a coherent SQL snapshot. No writes, external calls or broker delivery.

    All adapters use this admission boundary. A cursor is only a comparison
    token, never authority. Each read rechecks current owner identity.
    """
    positive(instance_id)
    with transaction.atomic():
        auth = authorize(actor=actor, operation="workflow.monitor", resource=f"workflow-instance:{instance_id}")
        if expected_epoch is not None and expected_epoch != auth.owner_epoch:
            raise PermissionDenied("Monitor authority changed.")
        instance = WorkflowInstance.objects.select_related(
            "revision__subject_revision", "subject",
        ).filter(pk=instance_id).first()
        if instance is None:
            raise WorkflowConflict("Workflow unavailable.")
        revision = instance.revision
        graph = revision.graph
        if revision.digest != digest(graph) or instance.subject.revision_id != revision.subject_revision_id:
            raise WorkflowConflict("Pinned workflow evidence conflicts.")
        groups = None
        if graph["schema_version"] == 2:
            from .live import projection

            history, groups = projection(instance)
            executions = [{**row, "token": "root", "child": instance.pk} for row in _executions(instance)]
            for group in groups:
                for token in group["tokens"]:
                    child = WorkflowInstance.objects.get(pk=token["instance"])
                    executions.extend({**row, "token": token["name"], "child": child.pk} for row in _executions(child))
        else:
            validate_graph(graph, revision.subject_revision.document)
            history, executions = _transitions(instance, graph), _executions(instance)
        data = {
            "schema_version": 1, "instance_id": instance.pk, "owner_epoch": auth.owner_epoch,
            "revision_id": instance.revision_id, "revision_digest": revision.digest,
            "sequence": instance.version, "subject_version": instance.subject.version,
            "step": instance.step, "status": instance.status,
            "diagram": diagram(graph), "history": history,
            "executions": executions,
        }
        from .external_observations import projection as external_projection

        from .failure_recovery import summarize

        data["external_executions"] = external_projection(instance)
        data["operational"] = summarize(instance, data["external_executions"])
        if groups is not None:
            data["groups"] = groups
            data["advanced"] = True
        encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        if len(encoded) > MAX_SNAPSHOT_BYTES:
            raise WorkflowConflict("Workflow snapshot exceeds transport budget.")
        return {**data, "cursor": hashlib.sha256(encoded).hexdigest()}
