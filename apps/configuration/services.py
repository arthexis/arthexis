"""Authorized internal service API; no provider or network operations."""

from contextlib import contextmanager

from django.core.exceptions import PermissionDenied
from django.db import OperationalError, transaction
from django.db.models import F

from apps.nodes.models import Node

from .codec import ConfigurationError, digest
from .models import Definition, Record, RecordLink, Revision, RevisionDependency
from .schema import identifier, validate_compatible, validate_document, validate_values


class ConfigurationConflict(ConfigurationError):
    """Stale version or SQLite contention; refresh before retrying."""


@contextmanager
def _owner_operation(actor, operation, resource):
    from apps.governance.services import local_operation

    with local_operation(actor=actor, operation=operation, resource=resource):
        yield


@contextmanager
def _atomic():
    try:
        with transaction.atomic():
            yield
    except OperationalError as exc:
        if "locked" in str(exc).lower() or "busy" in str(exc).lower():
            raise ConfigurationConflict("Database busy; refresh before retrying.") from exc
        raise


def _claim(model, pk, expected_version, **updates):
    if type(expected_version) is not int or expected_version < 1:
        raise ConfigurationConflict("Expected a positive record version.")
    # Make the CAS the first database write, rather than relying on row locks
    # (SQLite does not implement SELECT FOR UPDATE).
    count = model.objects.filter(pk=pk, version=expected_version).update(
        version=F("version") + 1, **updates
    )
    if count != 1:
        raise ConfigurationConflict("Record changed or is unavailable.")
    return model.objects.get(pk=pk)


def _dependencies(document):
    fields = validate_document(document)
    result = {}
    for key, field in fields.items():
        if field["type"] != "relation":
            continue
        target = field["target"]
        try:
            result[key] = Revision.objects.get(
                definition__key=target["definition"], number=target["revision"]
            )
        except Revision.DoesNotExist as exc:
            raise ConfigurationError("Relation target revision does not exist.") from exc
    return result


def _validate_draft(definition):
    targets = _dependencies(definition.draft)
    if definition.latest_revision:
        previous = Revision.objects.get(
            definition=definition, number=definition.latest_revision
        )
        validate_compatible(previous.document, definition.draft)
    return targets


def create_definition(*, key, document, actor):
    """Create an unpublished definition with a validated draft."""
    identifier(key)
    with _owner_operation(actor, "configuration.definition.create", f"definition:{key}"), _atomic():
        _dependencies(document)
        return Definition.objects.create(key=key, draft=document, updated_by=actor)


def save_draft(*, definition_id, expected_version, document, actor):
    """Replace the draft via CAS and invalidate any previous review."""
    validate_document(document)
    with _owner_operation(actor, "configuration.definition.update", f"definition:{definition_id}"), _atomic():
        definition = _claim(
            Definition, definition_id, expected_version, draft=document,
            reviewed_digest="", reviewed_by=None, updated_by=actor,
        )
        _validate_draft(definition)
        return definition


def review_draft(*, definition_id, expected_version, actor):
    """Record review of the exact validated draft digest."""
    with _owner_operation(actor, "configuration.definition.review", f"definition:{definition_id}"), _atomic():
        definition = _claim(Definition, definition_id, expected_version)
        _validate_draft(definition)
        definition.reviewed_digest = digest(definition.draft)
        definition.reviewed_by = actor
        definition.save(update_fields=("reviewed_digest", "reviewed_by"))
        return definition


def publish_draft(*, definition_id, expected_version, actor):
    """Publish a reviewed immutable revision and pinned dependencies atomically."""
    with _owner_operation(actor, "configuration.definition.publish", f"definition:{definition_id}"), _atomic():
        definition = _claim(Definition, definition_id, expected_version)
        targets = _validate_draft(definition)
        fingerprint = digest(definition.draft)
        if not definition.reviewed_by_id or definition.reviewed_digest != fingerprint:
            raise ConfigurationError("Exact draft must be reviewed before publication.")
        revision = Revision.objects.create(
            definition=definition,
            number=definition.latest_revision + 1,
            document=definition.draft,
            digest=fingerprint,
            reviewed_by=definition.reviewed_by,
            published_by=actor,
        )
        for key, target in targets.items():
            RevisionDependency.objects.create(
                revision=revision, field_id=key, target=target
            )
        definition.latest_revision = revision.number
        definition.reviewed_digest = ""
        definition.reviewed_by = None
        definition.updated_by = actor
        definition.save(update_fields=(
            "latest_revision", "reviewed_digest", "reviewed_by", "updated_by"
        ))
        return revision


def _record_data(revision, values, relations):
    normalized = validate_values(revision.document, values, relations)
    targets = {}
    dependencies = {
        item.field_id: item.target_id for item in revision.dependencies.all()
    }
    for key, record_id in relations.items():
        try:
            target = Record.objects.get(pk=record_id, revision_id=dependencies[key])
        except (Record.DoesNotExist, KeyError) as exc:
            raise ConfigurationError("Relation must target the pinned revision.") from exc
        targets[key] = target
    return normalized, targets


def _write_links(record, targets):
    record.links.all().delete()
    for key, target in targets.items():
        RecordLink.objects.create(record=record, field_id=key, target=target)


def create_record(*, revision_id, values, relations, actor, native_node_id=None):
    """Create a typed record or a Node extension without modifying Node itself."""
    with _owner_operation(actor, "configuration.record.create", f"revision:{revision_id}"), _atomic():
        revision = Revision.objects.get(pk=revision_id)
        is_native = revision.document["kind"] == "node_extension"
        if is_native != (native_node_id is not None):
            raise ConfigurationError("Record kind and native target do not match.")
        if is_native and not Node.objects.filter(pk=native_node_id).exists():
            raise ConfigurationError("Native Node does not exist.")
        normalized, targets = _record_data(revision, values, relations)
        record = Record.objects.create(
            definition=revision.definition, revision=revision,
            native_node_id=native_node_id, values=normalized, updated_by=actor,
        )
        _write_links(record, targets)
        return record


def update_record(*, record_id, expected_version, values, relations, actor,
                  delegation_id=None, task=None):
    """Replace values and links atomically without changing the pinned revision."""
    from apps.governance.services import local_operation

    with local_operation(
        actor=actor, operation="configuration.record.update",
        resource=f"record:{record_id}", delegation_id=delegation_id, task=task,
    ) as authority:
        if authority.delegation_id is not None and relations != {}:
            raise PermissionDenied("Delegated edits cannot alter relation links.")
        return _update_record(
            record_id, expected_version, values, relations, actor,
            preserve_links=authority.delegation_id is not None,
        )


def _update_record(record_id, expected_version, values, relations, actor, *, preserve_links=False):
    with _atomic():
        record = _claim(Record, record_id, expected_version, updated_by=actor)
        if preserve_links:
            relations = dict(record.links.values_list("field_id", "target_id"))
        normalized, targets = _record_data(record.revision, values, relations)
        record.values = normalized
        record.save(update_fields=("values",))
        if not preserve_links:
            _write_links(record, targets)
        return record


def read_record(*, record_id, actor, delegation_id=None, task=None):
    """Read scoped scalar record data; no linked-record traversal."""
    from apps.governance.services import local_operation

    with local_operation(
        actor=actor, operation="configuration.record.read",
        resource=f"record:{record_id}", delegation_id=delegation_id, task=task,
    ):
        record = Record.objects.get(pk=record_id)
        return {
            "id": record.pk, "revision_id": record.revision_id,
            "version": record.version, "values": record.values,
        }
