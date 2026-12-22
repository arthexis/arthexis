"""Read archived designs and verify pinned live revisions."""

from apps.configuration.codec import digest
from apps.governance.services import local_operation

from . import advanced, definitions
from .models import DesignerLayout, WorkflowDefinition, WorkflowRevision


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


def _revision(revision_id):
    definitions.positive(revision_id)
    row = WorkflowRevision.objects.select_related("subject_revision").filter(pk=revision_id).first()
    if row is None or row.graph.get("schema_version") != 2 or digest(row.graph) != row.digest:
        raise definitions.WorkflowConflict("Pinned advanced revision unavailable.")
    pins = advanced.validate(row.graph, row.subject_revision)
    if set(row.child_pins.values_list("child_id", flat=True)) != pins.keys():
        raise definitions.WorkflowConflict("Subworkflow pin ledger mismatch.")
    return row
