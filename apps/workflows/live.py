"""Explicit advanced parent commands; child tokens reuse the sequential ledger.

All state changes share the owner SQLite transaction. There is no worker,
automatic effect, provider fallback, or second execution scheduler.
"""

from uuid import UUID, uuid4

from django.db.models import F

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import local_operation

from . import definitions, designer
from .graph import edge_for, status_for
from .models import ChildToken, Execution, GroupSettlement, TokenGroup, WorkflowInstance

TERMINAL = ("success", "failure", "cancelled")
ACTION_TERMINAL = ("succeeded", "failed", "cancelled")
GROUP_KINDS = ("fork", "loop", "subworkflow")


def _parent(pk):
    definitions.positive(pk)
    row = WorkflowInstance.objects.select_related("revision", "subject").filter(pk=pk).first()
    if row is None or row.revision.graph.get("schema_version") != 2:
        raise definitions.WorkflowConflict("Advanced instance unavailable.")
    designer._revision(row.revision_id)
    if row.subject.revision_id != row.revision.subject_revision_id:
        raise definitions.WorkflowConflict("Subject revision mismatch.")
    projection(row)
    return row


def _groups(parent):
    rows = list(parent.token_groups.order_by("opened__sequence").select_related("opened", "settlement")[:161])
    if len(rows) > 160:
        raise definitions.WorkflowConflict("Group evidence exceeds published budget.")
    return rows


def _pending(parent):
    groups = list(parent.token_groups.filter(settlement__isnull=True).select_related("opened")[:2])
    if len(groups) > 1:
        raise definitions.WorkflowConflict("Conflicting active correlation groups.")
    return groups[0] if groups else None


def _tokens(group):
    return list(group.tokens.select_related("instance__revision", "instance__subject").order_by("name")[:5])


def check_token(instance, *, allow_root=False):
    """Common admission gate for sequential transitions and action preview/claim/dispatch."""
    token = ChildToken.objects.filter(instance=instance).select_related("group__parent").first()
    if token is None:
        if instance.revision.graph.get("schema_version") == 2:
            if not allow_root or instance.status != "active" or _pending(instance):
                raise definitions.WorkflowConflict("Use advanced parent commands.")
            projection(instance)
            return True
        return False
    group = token.group
    parent = group.parent
    if (parent.status != "active" or parent.step != group.node
            or GroupSettlement.objects.filter(group=group).exists()
            or group.tokens.filter(instance__status__in=("failure", "cancelled")).exists()):
        raise definitions.WorkflowConflict("Token group is settled or draining.")
    projection(parent)
    return True


def _refs(node, iteration):
    if node["kind"] == "fork":
        if iteration != 1:
            raise definitions.WorkflowConflict("Fork occurrence cannot repeat.")
        return node["branches"]
    if not 1 <= iteration <= node.get("count", 1):
        raise definitions.WorkflowConflict("Iteration outside published bound.")
    return {"iteration": node["revision"]}


def _check_group(group, parent):
    graph = parent.revision.graph
    node = graph["steps"].get(group.node)
    if (node is None or node["kind"] not in GROUP_KINDS
            or group.opened.instance_id != parent.pk or group.opened.revision_id != parent.revision_id
            or group.opened.outcome != "open-group" or group.opened.target_step != group.node):
        raise definitions.WorkflowConflict("Group opening evidence conflicts.")
    refs = _refs(node, group.iteration)
    tokens = _tokens(group)
    if {token.name for token in tokens} != refs.keys():
        raise definitions.WorkflowConflict("Required correlated tokens unavailable.")
    for token in tokens:
        child = token.instance
        ref = refs[token.name]
        if (child.revision_id != ref["id"] or child.revision.digest != ref["digest"]
                or digest(child.revision.graph) != ref["digest"] or child.subject_id != parent.subject_id):
            raise definitions.WorkflowConflict("Pinned child identity conflicts.")
    return tokens


def _action_state(child):
    return list(Execution.objects.filter(intent__instance=child).order_by("pk").values(
        "id", "state", "version", "fence", "intent__workflow_version",
    ))


def _token_state(group, parent):
    from .monitor import _executions, _transitions

    rows = []
    for token in _check_group(group, parent):
        child = token.instance
        _transitions(child, child.revision.graph)
        _executions(child)
        actions = _action_state(child)
        if child.status in TERMINAL and any(row["state"] not in ACTION_TERMINAL for row in actions):
            raise definitions.WorkflowConflict("Terminal child has unresolved action evidence.")
        rows.append({"name": token.name, "instance": child.pk, "revision": child.revision_id,
                     "step": child.step, "status": child.status, "version": child.version,
                     "executions": actions})
    return rows


def _preview(parent, operation, outcome, auth):
    if parent.status not in ("active", "cancelling"):
        raise definitions.WorkflowConflict("Parent is terminal.")
    group = _pending(parent)
    node = parent.revision.graph["steps"][parent.step]
    tokens = _token_state(group, parent) if group else []
    root_actions = _action_state(parent)
    if operation != "cancel" and any(row["state"] not in ACTION_TERMINAL for row in root_actions):
        raise definitions.WorkflowConflict("Root action delivery unresolved.")
    if parent.status == "cancelling" and operation != "cancel":
        raise definitions.WorkflowConflict("Parent cancellation requires draining.")
    if operation == "open":
        count = parent.token_groups.filter(node=parent.step).count()
        if group or node["kind"] not in GROUP_KINDS or count >= node.get("count", 1):
            raise definitions.WorkflowConflict("No unopened group at this occurrence.")
    elif operation == "settle":
        if group is None or not tokens:
            raise definitions.WorkflowConflict("No open group.")
        if all(token["status"] == "active" for token in tokens):
            raise definitions.WorkflowConflict("No terminal token evidence.")
        if (any(token["status"] == "active" for token in tokens)
                and not any(token["status"] in ("failure", "cancelled") for token in tokens)):
            raise definitions.WorkflowConflict("Join awaits all required tokens.")
    elif operation == "route":
        if group or node["kind"] not in ("wait", "decision"):
            raise definitions.WorkflowConflict("Explicit root route unavailable.")
        target = edge_for(parent.revision.graph, parent.step, outcome, parent.subject.values)
        if status_for(parent.revision.graph, target) != "failure":
            from .failure_recovery import require_route_ready

            require_route_ready(parent)
    elif operation != "cancel":
        raise ConfigurationError("Unknown advanced command.")
    if operation != "route" and outcome != "":
        raise ConfigurationError("Only named routes accept an outcome.")
    data = {"instance": parent.pk, "revision": parent.revision_id,
            "graph_digest": parent.revision.digest, "version": parent.version,
            "subject_version": parent.subject.version, "step": parent.step,
            "status": parent.status, "operation": operation, "outcome": outcome,
            "group": group.pk if group else None, "tokens": tokens, "root_actions": root_actions,
            "actor": auth.actor_id, "epoch": auth.owner_epoch}
    return {**data, "approval_digest": digest(data)}


def preview(*, actor, instance_id, operation, outcome=""):
    with local_operation(actor=actor, operation="workflow.advanced.preview", resource=f"workflow-instance:{instance_id}") as auth:
        return _preview(_parent(instance_id), operation, outcome, auth)


def _advance(parent, step, status, auth, command_id, fingerprint, outcome, approval):
    from .services import _receipt

    source = parent.step
    if WorkflowInstance.objects.filter(pk=parent.pk, version=parent.version).update(
        version=F("version") + 1, step=step, status=status,
    ) != 1:
        raise definitions.WorkflowConflict("Parent changed concurrently.")
    parent.refresh_from_db()
    return _receipt(parent, auth=auth, command_id=command_id, fingerprint=fingerprint,
                    source=source, outcome=outcome, subject_version=parent.subject.version,
                    approval=approval)


def _drain(group, parent, actor, auth):
    """Cancel only safe occurrences. Possible delivery stays unresolved."""
    from . import executions, services

    changed = False
    for token in _check_group(group, parent):
        child = token.instance
        if child.status != "active":
            continue
        for row in Execution.objects.filter(intent__instance=child).exclude(state__in=ACTION_TERMINAL):
            if row.state in ("queued", "claimed"):
                executions.cancel(actor=actor, execution_id=row.pk, expected_version=row.version)
                changed = True
        if Execution.objects.filter(intent__instance=child).exclude(state__in=ACTION_TERMINAL).exists():
            continue
        source = child.step
        if WorkflowInstance.objects.filter(pk=child.pk, version=child.version).update(
            version=F("version") + 1, status="cancelled",
        ) != 1:
            raise definitions.WorkflowConflict("Child changed concurrently.")
        child.refresh_from_db()
        command = uuid4()
        services._receipt(child, auth=auth, command_id=command,
                          fingerprint=digest({"group": group.pk, "child": child.pk, "cancel": str(command)}),
                          source=source, outcome="@cancel", subject_version=child.subject.version)
        changed = True
    return changed


def command(*, actor, instance_id, operation, expected_version, expected_subject_version,
            approval_digest, command_id, outcome=""):
    from . import services

    definitions.positive(instance_id)
    definitions.positive(expected_version)
    definitions.positive(expected_subject_version)
    if type(command_id) is not UUID or type(operation) is not str or type(outcome) is not str:
        raise ConfigurationError("Exact advanced command required.")
    with local_operation(actor=actor, operation="workflow.advanced.command", resource=f"workflow-instance:{instance_id}") as auth:
        fingerprint = digest({"operation": operation, "outcome": outcome, "instance": instance_id,
                              "version": expected_version, "subject_version": expected_subject_version,
                              "approval": approval_digest, "actor": auth.actor_id, "epoch": auth.owner_epoch})
        prior = services._replay(command_id, fingerprint)
        if prior is not None:
            return prior
        parent = _parent(instance_id)
        data = _preview(parent, operation, outcome, auth)
        if (data["version"] != expected_version or data["subject_version"] != expected_subject_version
                or data["approval_digest"] != approval_digest):
            raise definitions.WorkflowConflict("Exact advanced approval changed.")
        graph = parent.revision.graph
        node = graph["steps"][parent.step]
        group = _pending(parent)
        if operation == "open":
            iteration = parent.token_groups.filter(node=parent.step).count() + 1
            opened = _advance(parent, parent.step, "active", auth, command_id, fingerprint,
                              "open-group", approval_digest)
            group = TokenGroup.objects.create(parent=parent, node=parent.step, iteration=iteration, opened=opened)
            for name, ref in sorted(_refs(node, iteration).items()):
                child = services.start(actor=actor, revision_id=ref["id"], subject_id=parent.subject_id,
                                       expected_subject_version=expected_subject_version, command_id=uuid4())
                ChildToken.objects.create(group=group, name=name, instance_id=child.instance_id)
            return opened
        if operation == "route":
            target = edge_for(graph, parent.step, outcome, parent.subject.values)
            return _advance(parent, target, status_for(graph, target), auth, command_id, fingerprint,
                            outcome, approval_digest)
        if group is None:
            from . import executions

            for row in Execution.objects.filter(intent__instance=parent, state__in=("queued", "claimed")):
                executions.cancel(actor=actor, execution_id=row.pk, expected_version=row.version)
            if Execution.objects.filter(intent__instance=parent).exclude(state__in=ACTION_TERMINAL).exists():
                if parent.status == "cancelling":
                    raise definitions.WorkflowConflict("Root possible delivery unresolved; reconcile first.")
                return _advance(parent, parent.step, "cancelling", auth, command_id, fingerprint,
                                "drain-root", approval_digest)
            return _advance(parent, parent.step, "cancelled", auth, command_id, fingerprint,
                            "cancel-parent", approval_digest)
        tokens = _token_state(group, parent)
        # A failure wins over sibling cancellations; explicit parent cancellation
        # wins over any child outcome. Do not abandon unresolved effects.
        if operation == "cancel" or any(t["status"] in ("failure", "cancelled") for t in tokens):
            changed = _drain(group, parent, actor, auth)
            tokens = _token_state(group, parent)
            if any(t["status"] == "active" for t in tokens):
                if not changed and (operation != "cancel" or parent.status == "cancelling"):
                    raise definitions.WorkflowConflict("Possible delivery unresolved; reconcile first.")
                return _advance(parent, parent.step, "cancelling" if operation == "cancel" else "active",
                                auth, command_id, fingerprint, "drain-group", approval_digest)
        if any(t["status"] not in TERMINAL for t in tokens):
            raise definitions.WorkflowConflict("Required tokens are not terminal.")
        result = ("cancelled" if operation == "cancel" else
                  "failure" if any(t["status"] == "failure" for t in tokens) else
                  "cancelled" if any(t["status"] == "cancelled" for t in tokens) else "success")
        if operation == "cancel":
            target, status = parent.step, "cancelled"
        elif node["kind"] == "loop" and result == "success" and group.iteration < node["count"]:
            target, status = parent.step, "active"
        else:
            routing = graph["steps"][node["join"]] if node["kind"] == "fork" else node
            target = routing["edges"][result]["target"]
            status = status_for(graph, target)
        receipt = _advance(parent, target, status, auth, command_id, fingerprint,
                           "cancel-parent" if operation == "cancel" else "settle-" + result, approval_digest)
        GroupSettlement.objects.create(group=group, transition=receipt, result=result,
                                       evidence=tokens, digest=digest(tokens))
        return receipt


def projection(parent):
    """Read-only correlated token ledger and historical parent transition projection."""
    from .monitor import _executions

    designer._revision(parent.revision_id)
    _executions(parent)
    if parent.status in TERMINAL and any(row["state"] not in ACTION_TERMINAL for row in _action_state(parent)):
        raise definitions.WorkflowConflict("Terminal parent has unresolved action evidence.")
    groups = _groups(parent)
    history = list(parent.transitions.values("sequence", "revision_id", "source_step", "target_step",
                                             "outcome", "status", "subject_version")[:513])
    if len(history) != parent.version or not history or len(history) > 512:
        raise definitions.WorkflowConflict("Parent ledger incomplete.")
    if (history[0]["outcome"] != "start" or history[0]["source_step"] != ""
            or history[0]["target_step"] != parent.revision.graph["start"]):
        raise definitions.WorkflowConflict("Parent start evidence conflicts.")
    graph = parent.revision.graph
    openings = {group.opened.sequence: group for group in groups}
    settlements = {group.settlement.transition.sequence: group for group in groups if hasattr(group, "settlement")}
    if len(openings) != len(groups) or len(settlements) != sum(hasattr(group, "settlement") for group in groups):
        raise definitions.WorkflowConflict("Duplicate group evidence.")
    previous, previous_status, pending = "", "active", None
    counts = {}
    for index, row in enumerate(history, 1):
        if (row["sequence"] != index or row["revision_id"] != parent.revision_id
                or row["source_step"] != previous or row["target_step"] not in parent.revision.graph["steps"]):
            raise definitions.WorkflowConflict("Parent transition ledger conflicts.")
        target, status, outcome = row["target_step"], row["status"], row["outcome"]
        if index == 1:
            valid = status == "active" and index not in openings and index not in settlements
        elif previous_status not in ("active", "cancelling"):
            valid = False
        elif index in openings:
            group = openings[index]
            count = counts.get(previous, 0) + 1
            valid = (pending is None and previous_status == "active" and group.node == previous
                     and group.iteration == count and target == previous and status == "active"
                     and outcome == "open-group" and index not in settlements)
            pending = group.pk
            counts[previous] = count
        elif index in settlements:
            group = settlements[index]
            settled = group.settlement
            node = graph["steps"][previous]
            result = settled.result
            valid = pending == group.pk and group.node == previous and result in TERMINAL
            if outcome == "cancel-parent":
                valid = valid and result == "cancelled" and target == previous and status == "cancelled"
            elif valid:
                routing = graph["steps"][node["join"]] if node["kind"] == "fork" else node
                expected = (previous if node["kind"] == "loop" and result == "success"
                            and group.iteration < node["count"] else routing["edges"][result]["target"])
                valid = (previous_status == "active" and outcome == "settle-" + result
                         and target == expected and status == status_for(graph, target))
            pending = None
        elif outcome == "drain-group" and pending is not None:
            valid = target == previous and status in ("active", "cancelling") and not (
                previous_status == "cancelling" and status != "cancelling")
        elif outcome == "drain-root" and pending is None:
            valid = target == previous and status == "cancelling" and previous_status == "active"
        elif outcome == "cancel-parent" and pending is None and target == previous and status == "cancelled":
            valid = True
        else:
            node = graph["steps"][previous]
            edge = node.get("edges", {}).get(outcome)
            valid = (pending is None and previous_status == "active" and node["kind"] in ("wait", "decision")
                     and edge is not None and edge["target"] == target and status == status_for(graph, target))
        if not valid:
            raise definitions.WorkflowConflict("Invalid parent route or group evidence.")
        previous, previous_status = target, status
    if any(sequence > parent.version for sequence in (*openings, *settlements)):
        raise definitions.WorkflowConflict("Group receipt outside parent ledger.")
    if pending is not None and parent.status not in ("active", "cancelling"):
        raise definitions.WorkflowConflict("Terminal parent has an open group.")
    if previous != parent.step or history[-1]["status"] != parent.status:
        raise definitions.WorkflowConflict("Parent projection conflicts.")
    projections = []
    for group in groups:
        tokens = _token_state(group, parent)
        settled = getattr(group, "settlement", None)
        if settled and (settled.transition.instance_id != parent.pk or settled.digest != digest(settled.evidence)
                        or settled.evidence != tokens or any(token["status"] not in TERMINAL for token in tokens)
                        or (settled.result == "success" and any(token["status"] != "success" for token in tokens))
                        or (settled.result == "failure" and not any(token["status"] == "failure" for token in tokens))):
            raise definitions.WorkflowConflict("Settlement evidence conflicts.")
        projections.append({"id": group.pk, "node": group.node, "iteration": group.iteration,
                            "result": settled.result if settled else None, "tokens": tokens})
    return history, projections
