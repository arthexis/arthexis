"""Transactional owner-only sequential workflow commands and evidence.

No provider execution, broker handoff, arbitrary expressions or automatic
transition. All future UI/MCP adapters must use these same domain operations.
"""

from uuid import UUID

from django.db.models import F

from apps.configuration.codec import ConfigurationError, digest
from apps.configuration.models import Record
from apps.events.services import publish
from apps.governance.services import local_operation

from .definitions import WorkflowConflict, positive
from .graph import edge_for, status_for
from .models import Execution, Transition, WorkflowInstance, WorkflowRevision


def _command(value):
    if not isinstance(value, UUID):
        raise ConfigurationError("Command ID must be a UUID.")
    return value


def _replay(command_id, fingerprint):
    existing = Transition.objects.filter(command_id=command_id).first()
    if existing is not None and existing.request_digest != fingerprint:
        raise WorkflowConflict("Command ID already used for different intent.")
    return existing


def _receipt(instance, *, auth, command_id, fingerprint, source, outcome,
             subject_version, approval=""):
    # Persist intent in the same transaction as state and immutable ledger.
    envelope = publish(
        event_type="workflow.transitioned", producer="workflows",
        payload={"instance_id": instance.pk, "sequence": instance.version},
    )
    return Transition.objects.create(
        instance=instance, revision=instance.revision, sequence=instance.version,
        command_id=command_id, request_digest=fingerprint, approval_digest=approval,
        actor_id=auth.actor_id, owner_epoch=auth.owner_epoch,
        subject_version=subject_version, source_step=source, target_step=instance.step,
        outcome=outcome, status=instance.status, event=envelope,
    )


def start(*, actor, revision_id, subject_id, expected_subject_version, command_id):
    """Start one pinned workflow; exact duplicate commands return prior receipt."""
    positive(revision_id)
    positive(subject_id)
    positive(expected_subject_version)
    _command(command_id)
    with local_operation(actor=actor, operation="workflow.start", resource=f"record:{subject_id}") as auth:
        fingerprint = digest({
            "operation": "start", "revision": revision_id, "subject": subject_id,
            "subject_version": expected_subject_version,
            "actor": auth.actor_id, "epoch": auth.owner_epoch,
        })
        prior = _replay(command_id, fingerprint)
        if prior is not None:
            return prior
        try:
            revision = WorkflowRevision.objects.get(pk=revision_id)
            subject = Record.objects.get(pk=subject_id)
        except (WorkflowRevision.DoesNotExist, Record.DoesNotExist) as exc:
            raise WorkflowConflict("Workflow revision or subject unavailable.") from exc
        if subject.revision_id != revision.subject_revision_id or subject.version != expected_subject_version:
            raise WorkflowConflict("Subject revision or version changed.")
        if digest(revision.graph) != revision.digest:
            raise WorkflowConflict("Published graph integrity mismatch.")
        if revision.graph.get("schema_version") == 2:
            from .designer import _revision

            _revision(revision.pk)
        step = revision.graph["start"]
        instance = WorkflowInstance.objects.create(
            revision=revision, subject=subject, step=step,
            status=status_for(revision.graph, step),
        )
        return _receipt(
            instance, auth=auth, command_id=command_id, fingerprint=fingerprint,
            source="", outcome="start", subject_version=subject.version,
        )


def _preview(instance, outcome, auth):
    from .live import check_token

    check_token(instance)
    if instance.status != "active":
        raise WorkflowConflict("Workflow instance is terminal.")
    execution = Execution.objects.filter(
        intent__instance=instance, intent__workflow_version=instance.version,
    ).first()
    if execution is not None and execution.state not in ("succeeded", "failed", "cancelled"):
        raise WorkflowConflict("Action delivery unresolved; reconcile before transition.")
    subject = instance.subject
    target = edge_for(instance.revision.graph, instance.step, outcome, subject.values)
    if status_for(instance.revision.graph, target) != "failure":
        from .failure_recovery import require_route_ready

        require_route_ready(instance)
    intent = {
        "instance": instance.pk, "version": instance.version,
        "revision": instance.revision_id, "graph_digest": instance.revision.digest,
        "subject": subject.pk, "subject_version": subject.version,
        "source": instance.step, "target": target, "outcome": outcome,
        "actor": auth.actor_id, "epoch": auth.owner_epoch,
    }
    if execution is not None:
        intent["execution"] = {"id": execution.pk, "version": execution.version,
                               "state": execution.state}
    return {**intent, "approval_digest": digest(intent)}


def preview_transition(*, actor, instance_id, outcome):
    """Preview an exact currently available outcome, without transitioning."""
    positive(instance_id)
    with local_operation(actor=actor, operation="workflow.preview", resource=f"workflow-instance:{instance_id}") as auth:
        try:
            instance = WorkflowInstance.objects.select_related("revision", "subject").get(pk=instance_id)
        except WorkflowInstance.DoesNotExist as exc:
            raise WorkflowConflict("Workflow instance unavailable.") from exc
        return _preview(instance, outcome, auth)


def transition(*, actor, instance_id, outcome, expected_version,
               expected_subject_version, approval_digest, command_id):
    """Commit an explicitly authorized outcome and its durable receipt."""
    positive(instance_id)
    positive(expected_version)
    positive(expected_subject_version)
    _command(command_id)
    if type(outcome) is not str or type(approval_digest) is not str or len(approval_digest) != 64:
        raise ConfigurationError("Outcome and exact approval digest required.")
    with local_operation(actor=actor, operation="workflow.transition", resource=f"workflow-instance:{instance_id}") as auth:
        fingerprint = digest({
            "operation": "transition", "instance": instance_id, "outcome": outcome,
            "version": expected_version, "subject_version": expected_subject_version,
            "approval": approval_digest, "actor": auth.actor_id, "epoch": auth.owner_epoch,
        })
        prior = _replay(command_id, fingerprint)
        if prior is not None:
            return prior
        try:
            instance = WorkflowInstance.objects.select_related("revision", "subject").get(pk=instance_id)
        except WorkflowInstance.DoesNotExist as exc:
            raise WorkflowConflict("Workflow instance unavailable.") from exc
        if instance.version != expected_version or instance.subject.version != expected_subject_version:
            raise WorkflowConflict("Workflow or subject version changed.")
        intent = _preview(instance, outcome, auth)
        if intent["approval_digest"] != approval_digest:
            raise WorkflowConflict("Exact transition approval changed; preview again.")
        source = instance.step
        target = intent["target"]
        status = status_for(instance.revision.graph, target)
        if WorkflowInstance.objects.filter(pk=instance_id, version=expected_version).update(
            version=F("version") + 1, step=target, status=status,
        ) != 1:
            raise WorkflowConflict("Workflow changed concurrently.")
        instance.refresh_from_db()
        return _receipt(
            instance, auth=auth, command_id=command_id, fingerprint=fingerprint,
            source=source, outcome=outcome, subject_version=expected_subject_version,
            approval=approval_digest,
        )


def inspect(*, actor, instance_id):
    """Return current state, pinned graph and ordered committed transition history."""
    positive(instance_id)
    with local_operation(actor=actor, operation="workflow.inspect", resource=f"workflow-instance:{instance_id}"):
        try:
            instance = WorkflowInstance.objects.select_related("revision").get(pk=instance_id)
        except WorkflowInstance.DoesNotExist as exc:
            raise WorkflowConflict("Workflow instance unavailable.") from exc
        if instance.revision.graph.get("schema_version") == 2:
            from .live import projection

            history, groups = projection(instance)
            return {"id": instance.pk, "revision": instance.revision_id, "subject": instance.subject_id,
                    "step": instance.step, "status": instance.status, "version": instance.version,
                    "graph": instance.revision.graph, "history": history, "groups": groups}
        history = list(instance.transitions.values(
            "sequence", "source_step", "target_step", "outcome", "status",
            "subject_version", "actor_id", "owner_epoch", "approval_digest",
        ))
        return {
            "id": instance.pk, "revision": instance.revision_id, "subject": instance.subject_id,
            "step": instance.step, "status": instance.status, "version": instance.version,
            "graph": instance.revision.graph, "history": history,
        }
