"""Owner-governed release publication, independent operator recovery and dispatch gate."""

from uuid import UUID, uuid4

from django.core.exceptions import ObjectDoesNotExist, PermissionDenied
from django.db.models import F

from apps.configuration import services as config
from apps.configuration.codec import ConfigurationError, digest
from apps.configuration.models import Definition
from apps.events.services import publish
from apps.governance import services as governance
from apps.governance.models import OwnerState
from apps.workflows import definitions, monitor, services as workflows
from apps.workflows.models import Execution, WorkflowDefinition

from . import bundle
from .models import Publication, RecoveryState, Release

SEED_KEY = "arthexis-release"
SEED_SCHEMA = {"schema_version": 1, "kind": "record", "fields": [
    {"id": "release_digest", "type": "string", "required": True},
]}
SEED_GRAPH = {"schema_version": 1, "subject": {"definition": SEED_KEY, "revision": 1},
              "start": "review", "steps": {
                  "review": {"kind": "decision", "edges": {"approve": {"target": "accepted"},
                                                          "reject": {"target": "rejected"}}},
                  "accepted": {"kind": "terminal", "result": "success"},
                  "rejected": {"kind": "terminal", "result": "failure"},
              }}


def _state():
    state = RecoveryState.objects.select_related("active").filter(pk=1).first()
    if state is None:
        raise ConfigurationError("Independent bootstrap required.")
    rows = list(Release.objects.order_by("sequence").values_list("pk", "sequence", "previous_id", "origin")[:4097])
    previous = None
    if not rows or len(rows) > 4096 or rows[-1][0] != state.active_id:
        raise ConfigurationError("Accepted release pointer conflicts with history.")
    for sequence, (pk, number, predecessor, origin) in enumerate(rows, 1):
        if number != sequence or predecessor != previous or (sequence == 1 and origin not in ("bootstrap", "restore")) or (sequence > 1 and origin not in ("publication", "rollback")):
            raise ConfigurationError("Accepted release chain conflicts with history.")
        previous = pk
    if rows[0][3] == "restore" and state.mode != "restored":
        raise ConfigurationError("Restored release history cannot enable dispatch.")
    return state


def _verified(release):
    if digest(release.snapshot) != release.digest:
        raise ConfigurationError("Accepted release digest mismatch.")
    return bundle.verify_snapshot(release.snapshot)


def _release(snapshot, auth, origin, *, state=None, workflow=None, provenance=None):
    # Ensure the accepted release can actually be exported within the codec budget.
    bundle.envelope(snapshot, {"namespace": str(OwnerState.objects.get(pk=1).context_namespace),
                               "release": state.active.sequence + 1 if state else 1,
                               "release_digest": digest(snapshot)})
    event = publish(event_type="recovery.release.accepted", producer="recovery",
                    payload={"origin": origin, "digest": digest(snapshot),
                             **({"source": provenance} if provenance is not None else {})})
    row = Release.objects.create(sequence=state.active.sequence + 1 if state else 1,
                                 snapshot=snapshot, digest=digest(snapshot), origin=origin,
                                 actor_id=auth.actor_id, owner_epoch=auth.owner_epoch,
                                 workflow=workflow, previous=state.active if state else None, event=event)
    if state:
        # Mode never silently becomes enabled. Publication and rollback fence dispatch.
        mode = "restored" if state.mode == "restored" else "paused"
        if RecoveryState.objects.filter(pk=1, version=state.version).update(
            active=row, version=F("version") + 1, mode=mode,
        ) != 1:
            raise ConfigurationError("Release state changed.")
    else:
        RecoveryState.objects.create(active=row, mode="restored" if origin == "restore" else "paused")
    return row


def _seed():
    from apps.configuration.models import Revision
    from apps.workflows.models import WorkflowRevision

    schema = Revision.objects.filter(definition__key=SEED_KEY, number=1).first()
    workflow = WorkflowRevision.objects.filter(definition__key=SEED_KEY, number=1).first()
    if (schema is None or workflow is None or schema.document != SEED_SCHEMA
            or schema.digest != digest(SEED_SCHEMA) or workflow.graph != SEED_GRAPH
            or workflow.digest != digest(SEED_GRAPH) or workflow.subject_revision_id != schema.pk):
        raise ConfigurationError("Independent publication seed unavailable.")
    return schema, workflow


def bootstrap_locally(*, owner_id):
    """Trusted OS operator path; existing selected owner, no external authority."""
    with governance._atomic():
        state = governance._lock_owner()
        if state is None or state.owner_id != owner_id:
            raise PermissionDenied("Selected local owner required.")
        owner = governance._owner(state, state.owner)
        auth = governance.Authority(owner.pk, state.epoch)
        if RecoveryState.objects.exists() or Release.objects.exists():
            raise ConfigurationError("Recovery already initialized.")
        from apps.configuration.models import Revision
        from apps.workflows.models import WorkflowRevision

        if Revision.objects.exists() or WorkflowRevision.objects.exists():
            raise ConfigurationError("Bootstrap cannot accept preexisting published artifacts without review.")
        if Definition.objects.filter(key=SEED_KEY).exists() or WorkflowDefinition.objects.filter(key=SEED_KEY).exists():
            raise ConfigurationError("Reserved seed key already occupied.")
        draft = config.create_definition(actor=owner, key=SEED_KEY, document=SEED_SCHEMA)
        draft = config.review_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
        config.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
        draft = definitions.create_definition(actor=owner, key=SEED_KEY, graph=SEED_GRAPH)
        draft = definitions.review_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
        definitions.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
        row = _release(bundle.capture(), auth, "bootstrap")
        governance._event(auth, "recovery.bootstrap", "instance", local=True)
        return row


def preview(*, actor):
    with governance.local_operation(actor=actor, operation="recovery.preview", resource="instance"):
        state = _state()
        snapshot = bundle.capture()
        return {"digest": digest(snapshot), "version": state.version, "base": state.active_id,
                "configuration": len(snapshot["configuration"]), "workflows": len(snapshot["workflows"]),
                "skills": len(snapshot["skills"])}


def propose(*, actor, expected_version, expected_digest, command_id):
    if type(command_id) is not UUID:
        raise ConfigurationError("Exact publication command UUID required.")
    definitions.positive(expected_version)
    with governance.local_operation(actor=actor, operation="recovery.propose", resource="instance") as auth:
        fingerprint = digest({"version": expected_version, "digest": expected_digest,
                              "actor": auth.actor_id, "epoch": auth.owner_epoch})
        prior = Publication.objects.filter(command_id=command_id).first()
        if prior is not None:
            if prior.request_digest != fingerprint:
                raise ConfigurationError("Publication command reused.")
            return prior
        state = _state()
        snapshot = bundle.capture()
        if state.version != expected_version or digest(snapshot) != expected_digest:
            raise ConfigurationError("Publication preview changed.")
        schema, graph = _seed()
        record = config.create_record(actor=actor, revision_id=schema.pk,
                                      values={"release_digest": expected_digest}, relations={})
        receipt = workflows.start(actor=actor, revision_id=graph.pk, subject_id=record.pk,
                                  expected_subject_version=record.version, command_id=uuid4())
        event = publish(event_type="recovery.publication.proposed", producer="recovery",
                        payload={"command_id": str(command_id)})
        return Publication.objects.create(command_id=command_id, request_digest=fingerprint,
                                          snapshot=snapshot, digest=expected_digest,
                                          instance_id=receipt.instance_id, base=state.active,
                                          base_version=state.version, actor_id=auth.actor_id,
                                          owner_epoch=auth.owner_epoch, event=event)


def accept(*, actor, publication_id, expected_version, expected_digest):
    definitions.positive(publication_id)
    definitions.positive(expected_version)
    with governance.local_operation(actor=actor, operation="recovery.accept", resource=f"publication:{publication_id}") as auth:
        state = _state()
        row = Publication.objects.select_related("instance__subject").filter(pk=publication_id).first()
        if (row is None or row.actor_id != auth.actor_id or row.owner_epoch != auth.owner_epoch
                or row.base_id != state.active_id or row.base_version != state.version
                or state.version != expected_version or row.digest != expected_digest
                or digest(row.snapshot) != row.digest or digest(bundle.capture()) != row.digest):
            raise ConfigurationError("Exact publication proposal changed.")
        schema, graph = _seed()
        instance = row.instance
        snapshot = monitor.snapshot(actor=actor, instance_id=instance.pk, expected_epoch=auth.owner_epoch)
        terminal = instance.transitions.last()
        if (instance.revision_id != graph.pk or instance.subject.revision_id != schema.pk
                or instance.subject.version != 1 or instance.subject.values != {"release_digest": row.digest}
                or snapshot["status"] != "success" or snapshot["executions"]
                or terminal is None or terminal.outcome != "approve"
                or terminal.actor_id != auth.actor_id or terminal.owner_epoch != auth.owner_epoch
                or terminal.subject_version != 1 or not terminal.approval_digest):
            raise ConfigurationError("Exact current publication review required.")
        return _release(row.snapshot, auth, "publication", state=state, workflow=instance)


def _diagnostics():
    state = RecoveryState.objects.select_related("active").filter(pk=1).first()
    result = {"initialized": state is not None, "dispatch": False,
              "mode": state.mode if state else "uninitialized", "release_valid": False,
              "draft_valid": True, "invalid_draft_count": 0}
    if state:
        result.update({"version": state.version, "release": state.active.sequence, "digest": state.active.digest})
        try:
            _state()
            _verified(state.active)
            result["release_valid"] = True
        except (ConfigurationError, ObjectDoesNotExist, KeyError, TypeError):
            pass
        result["dispatch"] = state.mode == "enabled" and result["release_valid"]
    # Never return invalid document content or query a provider.
    for row in WorkflowDefinition.objects.all().order_by("pk").iterator(chunk_size=32):
        try:
            definitions._subject(row.draft)
        except (ConfigurationError, KeyError, TypeError):
            result["invalid_draft_count"] += 1
    from apps.configuration.services import _validate_draft

    for row in Definition.objects.all().order_by("pk").iterator(chunk_size=32):
        try:
            _validate_draft(row)
        except (ConfigurationError, ObjectDoesNotExist, KeyError, TypeError):
            result["invalid_draft_count"] += 1
    result["draft_valid"] = result["invalid_draft_count"] == 0
    result["unresolved_executions"] = Execution.objects.exclude(state__in=("succeeded", "failed", "cancelled")).count()
    return result


def diagnostics_locally():
    """Read-only, trusted local CLI; no working workflow or broker required."""
    from django.db import transaction

    with transaction.atomic():
        return _diagnostics()


def diagnostics(*, actor):
    with governance.local_operation(actor=actor, operation="recovery.diagnostics", resource="instance"):
        return _diagnostics()


def export(*, actor):
    with governance.local_operation(actor=actor, operation="recovery.export", resource="instance"):
        return _export()


def _export():
    state = _state()
    snapshot = _verified(state.active)
    source = OwnerState.objects.get(pk=1)
    return bundle.envelope(snapshot, {"namespace": str(source.context_namespace),
                                     "release": state.active.sequence, "release_digest": state.active.digest})


def pause_locally(*, owner_id, expected_version):
    """Independent pause; never enables dispatch or changes provider grants."""
    with governance._atomic():
        owner = governance._lock_owner()
        if owner is None or owner.owner_id != owner_id:
            raise PermissionDenied("Selected local owner required.")
        state = _state()
        if type(expected_version) is not int or state.version != expected_version:
            raise ConfigurationError("Recovery state changed.")
        if state.mode != "restored":
            state.mode = "paused"
        state.version += 1
        state.save(update_fields=("mode", "version"))
        governance._event(governance.Authority(owner.owner_id, owner.epoch),
                          "recovery.pause", "instance", local=True)
        return state


def rollback_locally(*, owner_id, expected_version, release_id, expected_digest):
    """Append a recovery release; never modify/delete published definitions or history."""
    definitions.positive(release_id)
    with governance._atomic():
        owner = governance._lock_owner()
        if owner is None or owner.owner_id != owner_id:
            raise PermissionDenied("Selected local owner required.")
        state = _state()
        target = Release.objects.filter(pk=release_id, sequence__lte=state.active.sequence).first()
        if (type(expected_version) is not int or state.version != expected_version
                or target is None or target.digest != expected_digest):
            raise ConfigurationError("Exact recovery release changed.")
        snapshot = _verified(target)
        auth = governance.Authority(owner.owner_id, owner.epoch)
        result = _release(snapshot, auth, "rollback", state=state,
                          provenance={"release": target.sequence, "digest": target.digest})
        governance._event(auth, "recovery.rollback", f"release:{target.pk}", local=True)
        return result


def resume(*, actor, expected_version, expected_digest):
    """Ordinary owner path only; restored clones never resume in this milestone."""
    with governance.local_operation(actor=actor, operation="recovery.resume", resource="instance"):
        state = _state()
        if (type(expected_version) is not int or state.version != expected_version
                or state.active.digest != expected_digest or state.mode != "paused"):
            raise ConfigurationError("Exact paused state required; restored clone cannot resume.")
        _verified(state.active)
        if Execution.objects.exclude(state__in=("succeeded", "failed", "cancelled")).exists():
            raise ConfigurationError("Resolve all outstanding execution evidence first.")
        state.mode = "enabled"
        state.version += 1
        state.save(update_fields=("mode", "version"))
        return state


def require_dispatch(instance=None):
    """Called inside local serialized admission. Legacy uninitialized databases unchanged."""
    state = RecoveryState.objects.select_related("active").filter(pk=1).first()
    if state is None:
        if Release.objects.exists():
            raise ConfigurationError("Recovery state missing; dispatch fenced.")
        return
    _state()
    if state.mode != "enabled":
        raise ConfigurationError("Recovery gate blocks new dispatch.")
    _verified(state.active)
    if instance is not None and not any(
        item["id"] == instance.revision_id and item["digest"] == instance.revision.digest
        for item in state.active.snapshot["workflows"]
    ):
        raise ConfigurationError("Workflow revision outside accepted release.")


def export_locally(*, owner_id):
    with governance._atomic():
        state = governance._lock_owner()
        if state is None or state.owner_id != owner_id:
            raise PermissionDenied("Selected local owner required.")
        owner = governance._owner(state, state.owner)
        archive = _export()
        governance._event(governance.Authority(owner.pk, state.epoch), "recovery.export", "instance", local=True)
        return archive
