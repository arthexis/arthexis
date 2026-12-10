"""Shared owner-authorized designer, semantic diff and simulation services."""

from uuid import UUID

from apps.configuration.codec import ConfigurationError, canonical_json, digest, loads
from apps.configuration.models import Record
from apps.events.services import publish
from apps.governance.services import local_operation

from . import advanced, definitions
from .models import DesignerLayout, SimulationReceipt, WorkflowDefinition, WorkflowRevision


def _definition(pk):
    definitions.positive(pk)
    row = WorkflowDefinition.objects.filter(pk=pk).first()
    if row is None:
        raise definitions.WorkflowConflict("Definition unavailable.")
    return row


def describe(*, actor, definition_id):
    with local_operation(actor=actor, operation="designer.describe", resource=f"workflow:{definition_id}") as auth:
        row = _definition(definition_id)
        fingerprint = digest(row.draft)
        layout = DesignerLayout.objects.filter(definition=row, graph_digest=fingerprint).first()
        return {"id": row.pk, "key": row.key, "version": row.version, "graph": row.draft,
                "digest": fingerprint, "layout": layout.coordinates if layout else {},
                "layout_version": layout.version if layout else 0,
                "reviewed": row.reviewed_digest == fingerprint and row.reviewed_epoch == auth.owner_epoch
                and row.reviewed_by_id == auth.actor_id,
                "latest_revision": row.latest_revision}


def save_document(*, actor, definition_id, expected_version, document, format="json"):
    return definitions.save_draft(actor=actor, definition_id=definition_id,
                                  expected_version=expected_version, graph=loads(document, format=format))


def save_layout(*, actor, definition_id, expected_digest, expected_version, coordinates):
    canonical_json(coordinates)
    if type(expected_version) is not int or not 0 <= expected_version <= 2**53 - 1:
        raise ConfigurationError("Invalid layout version.")
    with local_operation(actor=actor, operation="designer.layout.save", resource=f"workflow:{definition_id}"):
        row = _definition(definition_id)
        if digest(row.draft) != expected_digest:
            raise definitions.WorkflowConflict("Graph changed.")
        if type(coordinates) is not dict or coordinates.keys() - row.draft["steps"].keys():
            raise ConfigurationError("Unknown layout node.")
        for point in coordinates.values():
            if (type(point) is not list or len(point) != 2
                    or any(type(v) is not int or not 0 <= v <= 16000 for v in point)):
                raise ConfigurationError("Bounded integer layout coordinates required.")
        layout = DesignerLayout.objects.filter(definition=row, graph_digest=expected_digest).first()
        if (layout.version if layout else 0) != expected_version:
            raise definitions.WorkflowConflict("Layout changed.")
        if layout is None:
            layout = DesignerLayout.objects.create(definition=row, graph_digest=expected_digest, coordinates=coordinates)
        else:
            layout.version += 1
            layout.coordinates = coordinates
            layout.save(update_fields=("version", "coordinates"))
        return layout


def semantic_diff(*, actor, definition_id, revision_number):
    definitions.positive(revision_number)
    with local_operation(actor=actor, operation="designer.diff", resource=f"workflow:{definition_id}"):
        row = _definition(definition_id)
        prior = WorkflowRevision.objects.filter(definition=row, number=revision_number).first()
        if prior is None:
            raise definitions.WorkflowConflict("Revision unavailable.")
        before, after = prior.graph["steps"], row.draft["steps"]
        return {"added": sorted(after.keys() - before.keys()), "removed": sorted(before.keys() - after.keys()),
                "changed": sorted(key for key in before.keys() & after.keys() if before[key] != after[key]),
                "header_changed": any(prior.graph[key] != row.draft[key] for key in ("schema_version", "subject", "start")),
                "before": prior.digest, "after": digest(row.draft)}


def _revision(revision_id):
    definitions.positive(revision_id)
    row = WorkflowRevision.objects.select_related("subject_revision").filter(pk=revision_id).first()
    if row is None or row.graph.get("schema_version") != 2 or digest(row.graph) != row.digest:
        raise definitions.WorkflowConflict("Pinned advanced revision unavailable.")
    pins = advanced.validate(row.graph, row.subject_revision)
    if set(row.child_pins.values_list("child_id", flat=True)) != pins.keys():
        raise definitions.WorkflowConflict("Subworkflow pin ledger mismatch.")
    return row


def simulate(*, actor, revision_id, subject_id, expected_subject_version, choices, command_id):
    definitions.positive(revision_id)
    definitions.positive(subject_id)
    definitions.positive(expected_subject_version)
    if type(command_id) is not UUID:
        raise ConfigurationError("Exact simulation command UUID required.")
    with local_operation(actor=actor, operation="designer.simulate", resource=f"workflow-revision:{revision_id}") as auth:
        fingerprint = digest({"revision": revision_id, "subject": subject_id, "version": expected_subject_version,
                              "choices": choices, "actor": auth.actor_id, "epoch": auth.owner_epoch})
        prior = SimulationReceipt.objects.filter(command_id=command_id).first()
        if prior is not None:
            revision = _revision(prior.revision_id)
            if (prior.request_digest != fingerprint or prior.result_digest != digest(prior.result)
                    or prior.result["graph_digest"] != revision.digest or prior.result["effects"] is not False):
                raise definitions.WorkflowConflict("Simulation command conflicts.")
            return prior
        revision = _revision(revision_id)
        subject = Record.objects.filter(pk=subject_id, revision=revision.subject_revision,
                                        version=expected_subject_version).first()
        if subject is None:
            raise definitions.WorkflowConflict("Exact subject version unavailable.")
        result = advanced.simulate(revision.graph, revision.subject_revision, subject.values, choices)
        event = publish(event_type="workflow.simulated", producer="workflows",
                        payload={"revision_id": revision.pk, "command_id": str(command_id)})
        return SimulationReceipt.objects.create(
            revision=revision, subject=subject, subject_version=subject.version, command_id=command_id,
            request_digest=fingerprint, result=result, result_digest=digest(result),
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch, event=event,
        )


def replay(*, actor, receipt_id):
    definitions.positive(receipt_id)
    with local_operation(actor=actor, operation="designer.replay", resource=f"simulation:{receipt_id}"):
        row = SimulationReceipt.objects.filter(pk=receipt_id).first()
        if row is None or digest(row.result) != row.result_digest:
            raise definitions.WorkflowConflict("Simulation evidence unavailable.")
        revision = _revision(row.revision_id)
        if row.result["graph_digest"] != revision.digest or row.result["effects"] is not False:
            raise definitions.WorkflowConflict("Simulation evidence conflicts.")
        return {"id": row.pk, "revision": row.revision_id, "subject_version": row.subject_version,
                "result": row.result, "digest": row.result_digest}
