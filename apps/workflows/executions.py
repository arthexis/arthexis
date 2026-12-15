"""Owner-admitted, fixture-only durable action reconciliation.

State and evidence commit before any fixture effect. No live provider registry,
worker, automatic retries, or external authorization path.
"""

from datetime import timedelta
from uuid import UUID

from django.db import connection
from django.db.models import F
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.events.services import publish
from apps.governance.services import local_operation

from . import dispatch as dispatch_plan
from . import dispatch_provider, fixture_provider
from .dispatch_contract import ACTIONS, DEPLOYMENT_PROVIDER
from .action_registry import catalog, expected_result, specification, validate_inputs
from .definitions import WorkflowConflict, positive
from .models import ActionIntent, Execution, ExecutionEvent, WorkflowInstance

TERMINAL = frozenset({"succeeded", "failed", "cancelled"})
LEASE_SECONDS = 60


def discover(*, actor):
    with local_operation(actor=actor, operation="execution.catalog", resource="workflows"):
        return [
            {"action": spec.name, "version": spec.version, "provider": spec.provider,
             "effect": spec.effect, "parameters": dict(spec.parameters)}
            for spec in catalog()
        ]


def _instance(pk):
    positive(pk)
    try:
        return WorkflowInstance.objects.select_related("revision", "subject").get(pk=pk)
    except WorkflowInstance.DoesNotExist as exc:
        raise WorkflowConflict("Workflow unavailable.") from exc


def _preview(instance, action, inputs, auth, *, version=None):
    if instance.status != "active" or instance.revision.graph["steps"][instance.step]["kind"] != "wait":
        raise WorkflowConflict("Fixture actions require an active wait occurrence.")
    from .live import check_token

    managed = check_token(instance, allow_root=True)
    spec = specification(action, version)
    if managed and spec.provider != "fixture-v1":
        raise WorkflowConflict("Managed child tokens admit only local fixture actions.")
    normalized = validate_inputs(spec, inputs)
    if spec.provider == DEPLOYMENT_PROVIDER:
        from apps.deployments.adapter import verify_inputs

        verify_inputs(instance, action, normalized, auth)
    elif spec.provider in ACTIONS.values():
        dispatch_plan.verify_inputs(instance, action, normalized, auth, version=spec.version)
    data = {
        "instance": instance.pk, "workflow_version": instance.version,
        "workflow_revision": instance.revision_id, "graph_digest": instance.revision.digest,
        "subject": instance.subject_id, "subject_version": instance.subject.version,
        "action": spec.name, "action_version": spec.version, "provider": spec.provider,
        "effect": spec.effect, "inputs": normalized, "actor": auth.actor_id,
        "epoch": auth.owner_epoch,
    }
    return {**data, "approval_digest": digest(data)}


def preview(*, actor, instance_id, action, inputs):
    with local_operation(actor=actor, operation="execution.preview", resource=f"workflow-instance:{instance_id}") as auth:
        return _preview(_instance(instance_id), action, inputs, auth)


def _record(execution, auth, reason, evidence=None):
    event = publish(
        event_type="workflow.execution.changed", producer="workflows",
        payload={"execution_id": execution.pk, "sequence": execution.version,
                 "instance_id": execution.intent.instance_id},
    )
    return ExecutionEvent.objects.create(
        execution=execution, sequence=execution.version, state=execution.state,
        fence=execution.fence, reason=reason, actor_id=auth.actor_id,
        owner_epoch=auth.owner_epoch, evidence=evidence or {}, event=event,
    )


def queue(*, actor, instance_id, action, inputs, approval_digest, command_id):
    """Persist one exact approved intent per wait occurrence, before admission."""
    positive(instance_id)
    if not isinstance(command_id, UUID):
        raise ConfigurationError("Command ID must be a UUID.")
    with local_operation(actor=actor, operation="execution.queue", resource=f"workflow-instance:{instance_id}") as auth:
        prior = ActionIntent.objects.filter(command_id=command_id).first()
        if prior is not None:
            if (
                prior.instance_id != instance_id or prior.action != action
                or digest(prior.inputs) != digest(inputs)
                or prior.approval_digest != approval_digest
                or prior.actor_id != auth.actor_id or prior.owner_epoch != auth.owner_epoch
            ):
                raise WorkflowConflict("Command ID already used for different intent.")
            return prior.execution
        instance = _instance(instance_id)
        data = _preview(instance, action, inputs, auth)
        if data["approval_digest"] != approval_digest:
            raise WorkflowConflict("Action approval changed; preview again.")
        if ActionIntent.objects.filter(instance=instance, workflow_version=instance.version).exists():
            raise WorkflowConflict("Occurrence already has an action intent.")
        intent = ActionIntent.objects.create(
            instance=instance, workflow_version=instance.version,
            subject_version=data["subject_version"], action=data["action"],
            action_version=data["action_version"], effect=data["effect"],
            provider=data["provider"], inputs=data["inputs"], approval_digest=approval_digest,
            command_id=command_id, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch,
        )
        execution = Execution.objects.create(intent=intent)
        _record(execution, auth, "queued")
        return execution


def _get(pk):
    positive(pk)
    try:
        return Execution.objects.select_related("intent", "intent__instance").get(pk=pk)
    except Execution.DoesNotExist as exc:
        raise WorkflowConflict("Execution unavailable.") from exc


def _version(execution, expected_version):
    if execution.version != positive(expected_version):
        raise WorkflowConflict("Execution changed; inspect again.")


def _fresh(execution, auth):
    intent = execution.intent
    data = _preview(_instance(intent.instance_id), intent.action, intent.inputs, auth, version=intent.action_version)
    if (
        intent.owner_epoch != auth.owner_epoch or intent.actor_id != auth.actor_id
        or intent.action_version != data["action_version"] or intent.provider != data["provider"]
        or intent.effect != data["effect"] or intent.approval_digest != data["approval_digest"]
        or intent.workflow_version != data["workflow_version"]
        or intent.subject_version != data["subject_version"]
    ):
        raise WorkflowConflict("Approved action is stale; cancel or reconcile.")


def _change(execution, auth, state, reason, *, evidence=None, **changes):
    if Execution.objects.filter(pk=execution.pk, version=execution.version).update(
        state=state, version=F("version") + 1, **changes,
    ) != 1:
        raise WorkflowConflict("Concurrent execution change.")
    execution.refresh_from_db()
    _record(execution, auth, reason, evidence)
    return execution


def claim(*, actor, execution_id, expected_version):
    """Claim only a queued or expired pre-dispatch attempt; fence older claimants."""
    with local_operation(actor=actor, operation="execution.claim", resource=f"execution:{execution_id}") as auth:
        execution = _get(execution_id)
        _version(execution, expected_version)
        now = timezone.now()
        if execution.state != "queued" and not (
            execution.state == "claimed" and execution.lease_until is not None
            and execution.lease_until <= now
        ):
            raise WorkflowConflict("Execution not claimable; reconcile possible delivery.")
        _fresh(execution, auth)
        return _change(execution, auth, "claimed", "claimed", fence=execution.fence + 1,
                       lease_until=now + timedelta(seconds=LEASE_SECONDS))


def _begin_dispatch(*, actor, execution_id, expected_version, fence):
    """Durably cross the possible-delivery boundary exactly once."""
    with local_operation(actor=actor, operation="execution.dispatch", resource=f"execution:{execution_id}") as auth:
        execution = _get(execution_id)
        _version(execution, expected_version)
        if (
            execution.state != "claimed" or positive(fence) != execution.fence
            or execution.lease_until is None or execution.lease_until <= timezone.now()
        ):
            raise WorkflowConflict("Claim expired, fenced or already dispatched.")
        from apps.recovery.services import require_dispatch

        require_dispatch(execution.intent.instance)
        _fresh(execution, auth)
        return _change(execution, auth, "dispatching", "possible-delivery", lease_until=None)


def _receipt_evidence(execution, receipt):
    intent = execution.intent
    if receipt is None:
        return None
    try:
        spec = specification(intent.action, intent.action_version)
        expected = expected_result(spec, intent.inputs)
        if (
            receipt.invocation_id != intent.invocation_id or receipt.provider != intent.provider
            or receipt.approval_digest != intent.approval_digest or receipt.action != intent.action
            or type(receipt.action_version) is not int or type(receipt.fence) is not int
            or receipt.action_version != intent.action_version or receipt.fence != execution.fence
            or digest({"status": receipt.status, "result": receipt.result}) != digest(expected)
        ):
            return None
        return {"invocation_id": str(receipt.invocation_id), "provider": receipt.provider,
                "approval_digest": receipt.approval_digest, "fence": receipt.fence, **expected}
    except (AttributeError, ConfigurationError, TypeError):
        return None


def reconcile(*, actor, execution_id, expected_version):
    """Read simulated provider evidence, never dispatch or retry an action."""
    # Fixture observation is a local SQL read, not a network call.
    with local_operation(actor=actor, operation="execution.reconcile", resource=f"execution:{execution_id}") as auth:
        execution = _get(execution_id)
        _version(execution, expected_version)
        if execution.state in TERMINAL:
            return execution
        if execution.state not in ("dispatching", "uncertain", "accepted", "running"):
            raise WorkflowConflict("No possible delivery to reconcile.")
        try:
            controlled = execution.intent.provider in ACTIONS.values()
            observer = dispatch_provider.observe if controlled else fixture_provider.observe
            receipt = observer(execution.intent.invocation_id)
        except Exception:
            return _change(execution, auth, "uncertain", "observation-unavailable")
        evidence = (dispatch_provider.verified_evidence(execution, receipt) if controlled
                    else _receipt_evidence(execution, receipt))
        if controlled and evidence is not None:
            previous = execution.history.filter(reason="receipt-verified").last()
            if previous is not None:
                old = previous.evidence.get("provider_sequence", 0)
                if evidence["provider_sequence"] < old or (evidence["provider_sequence"] == old and evidence != previous.evidence):
                    evidence = None
                elif evidence == previous.evidence and execution.state == evidence["status"]:
                    return execution
        if evidence is None:
            return _change(execution, auth, "uncertain", "receipt-missing-or-mismatch")
        return _change(execution, auth, evidence["status"], "receipt-verified", evidence=evidence)


def dispatch(*, actor, execution_id, expected_version, fence):
    """Explicit fixture effect after committed admission; no automatic redispatch."""
    if connection.in_atomic_block or not connection.get_autocommit():
        raise WorkflowConflict("Dispatch requires an independent commit boundary.")
    execution = _begin_dispatch(actor=actor, execution_id=execution_id,
                                expected_version=expected_version, fence=fence)
    try:
        fixture_provider.execute(execution.intent, execution.fence)
    except Exception:
        # Delivery may have occurred. Reconcile only; never call execute again.
        pass
    return reconcile(actor=actor, execution_id=execution_id, expected_version=execution.version)


def cancel(*, actor, execution_id, expected_version):
    with local_operation(actor=actor, operation="execution.cancel", resource=f"execution:{execution_id}") as auth:
        execution = _get(execution_id)
        _version(execution, expected_version)
        if execution.state in TERMINAL:
            return execution
        if execution.state in ("queued", "claimed"):
            return _change(execution, auth, "cancelled", "cancelled-before-delivery", lease_until=None)
        if execution.state in ("dispatching", "uncertain", "accepted", "running"):
            return _change(execution, auth, "uncertain", "cancellation-unconfirmed", lease_until=None)
        raise WorkflowConflict("Unknown execution state.")


def inspect(*, actor, execution_id):
    with local_operation(actor=actor, operation="execution.inspect", resource=f"execution:{execution_id}"):
        execution = _get(execution_id)
        return {
            "id": execution.pk, "state": execution.state, "version": execution.version,
            "fence": execution.fence, "invocation_id": str(execution.intent.invocation_id),
            "action": execution.intent.action, "provider": execution.intent.provider,
            "effect": execution.intent.effect, "approval_digest": execution.intent.approval_digest,
            "history": list(execution.history.values("sequence", "state", "fence", "reason",
                                                     "actor_id", "owner_epoch", "evidence")),
        }
