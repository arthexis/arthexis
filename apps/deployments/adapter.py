"""Fixture-only deployment routing, acceptance and separately approved rollback."""

from types import SimpleNamespace

from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.demand.contracts import positive
from apps.demand.models import Repository, Reservation, WorkspaceEntry
from apps.demand.workspace import _blockers
from apps.events.services import publish
from apps.governance.models import OwnerState
from apps.governance.services import local_operation
from apps.workflows.models import Execution, WorkflowInstance

from .fixtures import PROVIDER, TARGETS, catalog
from .models import DeploymentDecision, PlanApproval
from .services import PlanConflict, _current, _latest, _plan, _state, _stored

DEPLOY = "fixture.gway.deploy"
ROLLBACK = "fixture.gway.rollback"
ROUTE = "gway-approved-route-fixture-v1"


def discover(*, actor):
    with local_operation(actor=actor, operation="deployment.route.discover", resource="deployment"):
        return {"provider": PROVIDER, "route": ROUTE, "targets": list(TARGETS[:2]),
                "fixture_only": True, "live_available": False,
                "live_gates": [688, 689, 690], "ssh_fallback": False}


def _scope(stored, target, now):
    entry = catalog(stored["arguments"]["catalog_id"])
    if entry != stored["catalog"] or target not in TARGETS[:2]:
        raise PlanConflict("Fixture route or catalog unavailable.")
    if not Repository.objects.filter(
        provider="github-fixture-v1", external_id=entry["repository_id"], enabled=True,
    ).exists():
        raise PlanConflict("Repository scope revoked.")
    inventory, status = _latest("inventory", entry["id"], "", now)
    if status != "current":
        raise PlanConflict("Current fixture ownership required.")
    item = next((item for item in inventory.payload["targets"] if item["id"] == target), None)
    if item is None or item["ownership"] != "local" or item["identity"] != "identity:" + target:
        raise PlanConflict("Fixture target not admitted.")
    return inventory, item


def _terminal(execution_id):
    positive(execution_id)
    from apps.workflows import dispatch_provider

    execution = Execution.objects.select_related("intent").filter(pk=execution_id).first()
    if execution is None or execution.intent.provider != PROVIDER or execution.state not in ("succeeded", "failed"):
        raise PlanConflict("Verified terminal deployment execution required.")
    intent = execution.intent
    if intent.action not in (DEPLOY, ROLLBACK):
        raise PlanConflict("Deployment action unavailable.")
    receipt = dispatch_provider.observe(intent.invocation_id)
    evidence = dispatch_provider.verified_evidence(execution, receipt)
    event = execution.history.order_by("-sequence").first()
    if (evidence is None or not evidence["admitted"] or evidence["status"] != execution.state
            or event is None or event.sequence != execution.version or event.reason != "receipt-verified"
            or event.evidence != evidence):
        raise PlanConflict("Terminal provider evidence unavailable.")
    plan = _plan(intent.inputs["plan_id"])
    stored, _ = _stored(plan)
    if intent.inputs["plan_digest"] != plan.digest:
        raise PlanConflict("Execution plan digest mismatch.")
    return execution, plan, stored, receipt, evidence


def _post_evidence(execution_id, kind, auth, *, pending_intent_id=None):
    execution, plan, stored, receipt, evidence = _terminal(execution_id)
    inputs = execution.intent.inputs
    target, revision = inputs["destination"], inputs["revision"]
    if (stored["arguments"]["targets"] != [target]
            or inputs["route"] != ROUTE
            or (execution.intent.action == DEPLOY and stored["arguments"]["revision"] != revision)):
        raise PlanConflict("Execution target differs from plan.")
    inventory, item = _scope(stored, target, timezone.now())
    probe, status = _latest("probe", stored["arguments"]["catalog_id"], target, timezone.now())
    if (status != "current" or probe.observed_at <= receipt.created_at
            or item["component"] != "managed"):
        raise PlanConflict("Independent post-execution probe and managed identity required.")
    # Later possible delivery invalidates evidence for the earlier execution,
    # even before a new terminal receipt or probe is available.
    if Execution.objects.filter(intent__provider=PROVIDER, intent__inputs__destination=target,
                                history__reason="possible-delivery",
                                history__created_at__gt=receipt.created_at).exclude(pk=execution.pk).exclude(intent_id=pending_intent_id).exists():
        raise PlanConflict("Later possible delivery invalidates this decision.")
    state = _state(probe, status, revision)
    if kind == "accepted":
        if execution.state != "succeeded" or not state["desired_activated"] or not state["runtime_healthy"]:
            raise PlanConflict("Execution success alone is not acceptance.")
        desired = revision
    elif kind == "rollback":
        if execution.intent.action != DEPLOY:
            raise PlanConflict("Rollback cannot recursively authorize rollback.")
        previous = stored["targets"][0]["current"]["activated_revision"]
        if (previous is None or previous == revision
                or state["current"]["activated_revision"] != revision):
            raise PlanConflict("Exact prior activation and changed active revision required.")
        desired = previous
    else:
        raise PlanConflict("Unknown decision.")
    data = {
        "kind": kind, "execution_id": execution.pk, "execution_version": execution.version,
        "plan_id": plan.pk, "plan_digest": plan.digest,
        "receipt_digest": digest(evidence), "target": target, "revision": desired,
        "inventory_id": inventory.pk, "inventory_digest": inventory.digest,
        "probe_id": probe.pk, "probe_digest": probe.digest, "route": ROUTE,
        "actor": auth.actor_id, "owner_epoch": auth.owner_epoch,
    }
    return execution, plan, data


def decision_preview(*, actor, execution_id, kind):
    with local_operation(actor=actor, operation="deployment.decision.preview", resource=f"execution:{execution_id}") as auth:
        _, _, data = _post_evidence(execution_id, kind, auth)
        return {"evidence": data, "digest": digest(data), "live_available": False}


def decide(*, actor, execution_id, kind, expected_digest):
    """Explicit owner decision; never dispatches or modifies observations."""
    with local_operation(actor=actor, operation="deployment.decision.record", resource=f"execution:{execution_id}") as auth:
        execution, plan, data = _post_evidence(execution_id, kind, auth)
        fingerprint = digest(data)
        if fingerprint != expected_digest:
            raise PlanConflict("Decision evidence changed.")
        prior = DeploymentDecision.objects.filter(execution=execution, kind=kind, digest=fingerprint).first()
        if prior is not None:
            return prior
        event = publish(event_type="deployment.decision.recorded", producer="deployments",
                        payload={"execution_id": execution.pk, "kind": kind})
        return DeploymentDecision.objects.create(
            execution=execution, plan=plan, kind=kind, evidence=data, digest=fingerprint,
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch, event=event,
        )


def _decision(decision_id, kind, auth, *, pending_intent_id=None):
    if type(decision_id) is not int or not 1 <= decision_id <= 2**53 - 1:
        raise PlanConflict("Current explicit decision required.")
    row = DeploymentDecision.objects.filter(pk=decision_id, kind=kind).first()
    if row is None or row.actor_id != auth.actor_id or row.owner_epoch != auth.owner_epoch:
        raise PlanConflict("Current explicit decision required.")
    _, plan, data = _post_evidence(row.execution_id, kind, auth, pending_intent_id=pending_intent_id)
    if row.plan_id != plan.pk or row.evidence != data or row.digest != digest(data):
        raise PlanConflict("Decision evidence changed.")
    return row


def rollout_gate(decision_id, arguments, entry, variables_digest, auth):
    """Exactly one remaining fixture target after a current accepted canary."""
    if decision_id is None or arguments["targets"] != ["fixture-secondary"]:
        return False
    try:
        row = _decision(decision_id, "accepted", auth)
        stored, _ = _stored(row.plan)
        original = stored["arguments"]
        return (row.execution.intent.action == DEPLOY and original["phase"] == "canary"
                and original["targets"] == ["fixture-canary"]
                and all(original[key] == arguments[key] for key in (
                    "package_id", "pull_id", "catalog_id", "operation", "revision",
                ))
                and stored["catalog"] == entry and stored["variables_digest"] == variables_digest)
    except ConfigurationError:
        return False


def _inputs(instance, action, plan_id, decision_id, auth):
    plan = _plan(plan_id)
    stored, _ = _stored(plan)
    if (instance.subject_id != plan.package.demand.record_id or instance.status != "active"
            or instance.revision.graph["steps"][instance.step]["kind"] != "wait"
            or not WorkspaceEntry.objects.filter(demand=plan.package.demand, workflow=instance).exists()
            or _blockers(plan.package.demand, instance)):
        raise PlanConflict("Selected request workflow unavailable.")
    reservation = Reservation.objects.filter(demand=plan.package.demand, released_at__isnull=True).first()
    if reservation is None:
        raise PlanConflict("Procedural reservation required.")
    if action == DEPLOY:
        approval = PlanApproval.objects.filter(plan=plan, actor_id=auth.actor_id,
                                               owner_epoch=auth.owner_epoch, digest=plan.digest).first()
        if decision_id != 0 or approval is None or not _current(plan, auth):
            raise PlanConflict("Current approved plan required.")
        targets = stored["arguments"]["targets"]
        if len(targets) != 1:
            raise PlanConflict("One exact fixture target per execution.")
        target, revision = targets[0], stored["arguments"]["revision"]
        binding = {"approval": approval.pk}
    elif action == ROLLBACK:
        row = _decision(decision_id, "rollback", auth)
        if row.plan_id != plan.pk:
            raise PlanConflict("Rollback approval belongs to another plan.")
        target, revision = row.evidence["target"], row.evidence["revision"]
        binding = {"decision": row.pk, "digest": row.digest, "original_execution": row.execution_id}
    else:
        raise PlanConflict("Unknown fixture deployment action.")
    _scope(stored, target, timezone.now())
    # A different unresolved possible delivery on this target cannot be
    # bypassed by freezing a new plan or choosing another workflow.
    if Execution.objects.filter(intent__provider=PROVIDER, intent__inputs__destination=target,
                                state__in=("dispatching", "uncertain", "accepted", "running")).exclude(
        intent__instance=instance, intent__workflow_version=instance.version,
    ).exists():
        raise PlanConflict("Prior possible delivery on this target is unresolved.")
    return {"plan_id": plan.pk, "decision_id": decision_id, "plan_digest": plan.digest,
            "destination": target, "revision": revision, "route": ROUTE,
            "binding_digest": digest({**binding, "reservation": reservation.pk,
                                      "instance": instance.pk, "occurrence": instance.version})}


def prepare(*, actor, instance_id, action, plan_id, decision_id=0):
    positive(instance_id)
    with local_operation(actor=actor, operation="deployment.dispatch.prepare", resource=f"workflow-instance:{instance_id}") as auth:
        instance = WorkflowInstance.objects.filter(pk=instance_id).first()
        if instance is None:
            raise PlanConflict("Workflow unavailable.")
        return _inputs(instance, action, plan_id, decision_id, auth)


def verify_inputs(instance, action, inputs, auth):
    expected = _inputs(instance, action, inputs["plan_id"], inputs["decision_id"], auth)
    if expected != inputs:
        raise PlanConflict("Exact deployment intent changed.")


def provider_permits(intent):
    """Independent fixture-side admission after possible delivery.

    The simulated provider reads its own current scope and exact plan approval
    under its admission lock. It never calls a real controller.
    """
    try:
        state = OwnerState.objects.get(pk=1)
        if state.epoch != intent.owner_epoch or state.owner_id != intent.actor_id or not state.owner.is_active or not state.owner.is_superuser:
            return False
        auth = SimpleNamespace(actor_id=intent.actor_id, owner_epoch=intent.owner_epoch)
        plan = _plan(intent.inputs["plan_id"])
        stored, _ = _stored(plan)
        if plan.digest != intent.inputs["plan_digest"] or intent.inputs["route"] != ROUTE:
            return False
        target = intent.inputs["destination"]
        _, item = _scope(stored, target, timezone.now())
        if intent.action == DEPLOY:
            if (stored["arguments"]["targets"] != [target] or stored["arguments"]["revision"] != intent.inputs["revision"]
                    or not _current(plan, auth) or not PlanApproval.objects.filter(
                        plan=plan, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch, digest=plan.digest,
                    ).exists()):
                return False
            expected = "absent" if stored["arguments"]["operation"] == "install" else "managed"
            return item["component"] == expected
        if intent.action == ROLLBACK:
            row = _decision(intent.inputs["decision_id"], "rollback", auth, pending_intent_id=intent.pk)
            return (row.plan_id == plan.pk and row.evidence["target"] == target
                    and row.evidence["revision"] == intent.inputs["revision"] and item["component"] == "managed")
        return False
    except (ConfigurationError, OwnerState.DoesNotExist, KeyError, TypeError):
        return False
