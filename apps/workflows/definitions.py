"""Owner-reviewed canonical workflow configuration lifecycle."""

from django.db.models import F

from apps.configuration.codec import ConfigurationError, digest
from apps.configuration.models import Revision
from apps.configuration.schema import identifier
from apps.governance.services import local_operation

from .graph import subject_reference, validate_graph
from .models import WorkflowDefinition, WorkflowRevision, WorkflowRevisionDependency


class WorkflowConflict(ConfigurationError):
    """Stale workflow command or approval; inspect current state."""


def positive(value):
    if type(value) is not int or not 1 <= value <= 2**53 - 1:
        raise WorkflowConflict("Expected a positive portable integer.")
    return value


def _subject(graph):
    ref = subject_reference(graph)
    try:
        revision = Revision.objects.get(
            definition__key=ref["definition"], number=ref["revision"],
        )
    except Revision.DoesNotExist as exc:
        raise ConfigurationError("Workflow subject revision unavailable.") from exc
    if graph["schema_version"] == 2:
        from .advanced import validate

        validate(graph, revision)
    else:
        validate_graph(graph, revision.document)
    return revision


def _claim(pk, version, **changes):
    positive(version)
    if WorkflowDefinition.objects.filter(pk=pk, version=version).update(
        version=F("version") + 1, **changes,
    ) != 1:
        raise WorkflowConflict("Workflow draft changed or unavailable.")
    return WorkflowDefinition.objects.get(pk=pk)


def create_definition(*, actor, key, graph):
    """Create a validated but unpublished graph."""
    identifier(key)
    with local_operation(actor=actor, operation="workflow.definition.create", resource=f"workflow:{key}"):
        _subject(graph)
        if WorkflowDefinition.objects.filter(key=key).exists():
            raise WorkflowConflict("Definition key already exists.")
        return WorkflowDefinition.objects.create(key=key, draft=graph)


def save_draft(*, actor, definition_id, expected_version, graph):
    """Edit a draft and invalidate its review."""
    with local_operation(actor=actor, operation="workflow.definition.update", resource=f"workflow:{definition_id}"):
        _subject(graph)
        return _claim(
            definition_id, expected_version, draft=graph, reviewed_digest="",
            reviewed_epoch=None, reviewed_by=None,
        )


def review_draft(*, actor, definition_id, expected_version):
    """Review the current graph in the current owner epoch."""
    with local_operation(actor=actor, operation="workflow.definition.review", resource=f"workflow:{definition_id}") as auth:
        definition = _claim(definition_id, expected_version)
        _subject(definition.draft)
        definition.reviewed_digest = digest(definition.draft)
        definition.reviewed_epoch = auth.owner_epoch
        definition.reviewed_by_id = auth.actor_id
        definition.save(update_fields=("reviewed_digest", "reviewed_epoch", "reviewed_by"))
        return definition


def publish_draft(*, actor, definition_id, expected_version):
    """Publish an immutable graph pinned to an exact subject schema revision."""
    with local_operation(actor=actor, operation="workflow.definition.publish", resource=f"workflow:{definition_id}") as auth:
        definition = _claim(definition_id, expected_version)
        subject = _subject(definition.draft)
        fingerprint = digest(definition.draft)
        if (
            definition.reviewed_by_id != auth.actor_id
            or definition.reviewed_epoch != auth.owner_epoch
            or definition.reviewed_digest != fingerprint
        ):
            raise WorkflowConflict("Review the exact draft in the current owner epoch.")
        revision = WorkflowRevision.objects.create(
            definition=definition, number=definition.latest_revision + 1,
            graph=definition.draft, digest=fingerprint, subject_revision=subject,
            reviewed_by_id=auth.actor_id, published_by_id=auth.actor_id,
            owner_epoch=auth.owner_epoch,
        )
        if revision.graph["schema_version"] == 2:
            from .advanced import validate

            for child in validate(revision.graph, subject).values():
                WorkflowRevisionDependency.objects.create(parent=revision, child=child)
        definition.latest_revision = revision.number
        definition.reviewed_digest = ""
        definition.reviewed_epoch = None
        definition.reviewed_by = None
        definition.save(update_fields=("latest_revision", "reviewed_digest", "reviewed_epoch", "reviewed_by"))
        return revision
