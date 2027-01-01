import pytest
from django.core.exceptions import PermissionDenied

from apps.configuration.codec import ConfigurationError, digest
from apps.configuration.models import Record, Revision
from apps.configuration.services import (
    ConfigurationConflict,
    create_definition,
    create_record,
    publish_draft,
    review_draft,
    save_draft,
    update_record,
)
from apps.nodes.models import Node, NodeRole
from apps.governance.services import bootstrap_owner

pytestmark = pytest.mark.django_db


@pytest.fixture
def actor(django_user_model):
    user = django_user_model.objects.create_superuser(username="config-owner")
    bootstrap_owner(actor=user)
    return user


def document(*fields, kind="record"):
    return {"schema_version": 1, "kind": kind, "fields": list(fields)}


def publish(key, definition, actor):
    draft = create_definition(key=key, document=definition, actor=actor)
    reviewed = review_draft(definition_id=draft.pk, expected_version=1, actor=actor)
    return publish_draft(
        definition_id=draft.pk, expected_version=reviewed.version, actor=actor
    )


def test_review_cas_and_immutable_revision(actor):
    first = document({"id": "name", "type": "string"})
    draft = create_definition(key="work", document=first, actor=actor)
    with pytest.raises(ConfigurationError):
        publish_draft(definition_id=draft.pk, expected_version=1, actor=actor)
    draft.refresh_from_db()
    assert draft.version == 1
    reviewed = review_draft(definition_id=draft.pk, expected_version=1, actor=actor)
    with pytest.raises(ConfigurationConflict):
        save_draft(definition_id=draft.pk, expected_version=1, document=first, actor=actor)
    revision = publish_draft(
        definition_id=draft.pk, expected_version=reviewed.version, actor=actor
    )
    assert revision.digest == digest(first)
    assert revision.number == 1
    revision.document = {}
    with pytest.raises(ConfigurationError):
        revision.save()
    with pytest.raises(ConfigurationError):
        Revision.objects.filter(pk=revision.pk).update(document={})
    with pytest.raises(ConfigurationError):
        revision.delete()
    assert Revision.objects.get(pk=revision.pk).document == first


def test_compatible_revision_and_pinned_record(actor):
    first = document({"id": "name", "type": "string"})
    rev = publish("work", first, actor)
    old = create_record(
        revision_id=rev.pk, values={"name": "old"}, relations={}, actor=actor
    )
    definition = rev.definition
    definition.refresh_from_db()
    with pytest.raises(ConfigurationError):
        save_draft(
            definition_id=definition.pk, expected_version=definition.version,
            document=document({"id": "name", "type": "integer"}), actor=actor,
        )
    second = document(
        *first["fields"], {"id": "priority", "type": "integer", "required": True, "default": 1}
    )
    draft = save_draft(
        definition_id=definition.pk, expected_version=definition.version,
        document=second, actor=actor,
    )
    reviewed = review_draft(
        definition_id=draft.pk, expected_version=draft.version, actor=actor
    )
    new = publish_draft(
        definition_id=draft.pk, expected_version=reviewed.version, actor=actor
    )
    assert new.number == 2
    assert old.revision_id == rev.pk
    assert create_record(
        revision_id=new.pk, values={}, relations={}, actor=actor
    ).values == {"priority": 1}
    assert Record.objects.get(pk=old.pk).values == {"name": "old"}


def test_relations_native_extension_and_rollback(actor):
    target = publish("project", document(), actor)
    project = create_record(revision_id=target.pk, values={}, relations={}, actor=actor)
    field = {
        "id": "project", "type": "relation", "required": True,
        "target": {"definition": "project", "revision": 1},
    }
    with pytest.raises(ConfigurationError):
        create_definition(
            key="bad", document=document({**field, "target": {
                "definition": "missing", "revision": 1,
            }}), actor=actor,
        )
    rev = publish("node-meta", document(field, kind="node_extension"), actor)
    node = Node.objects.create(identifier="test-node", display_name="Node", role=NodeRole.CONTROL)
    record = create_record(
        revision_id=rev.pk, values={}, relations={"project": project.pk},
        native_node_id=node.pk, actor=actor,
    )
    assert record.links.get().target_id == project.pk
    assert rev.dependencies.get().target_id == target.pk
    assert node.display_name == "Node"
    with pytest.raises(ConfigurationError):
        update_record(
            record_id=record.pk, expected_version=1, values={},
            relations={"project": record.pk}, actor=actor,
        )
    record.refresh_from_db()
    assert record.version == 1
    assert record.links.get().target_id == project.pk
    update_record(
        record_id=record.pk, expected_version=1, values={},
        relations={"project": project.pk}, actor=actor,
    )
    with pytest.raises(ConfigurationConflict):
        update_record(
            record_id=record.pk, expected_version=1, values={},
            relations={"project": project.pk}, actor=actor,
        )


def test_unprivileged_actor_cannot_create(django_user_model):
    actor = django_user_model.objects.create_user(username="unprivileged")
    with pytest.raises(PermissionDenied):
        create_definition(key="denied", document=document(), actor=actor)


def test_edit_invalidates_review(actor):
    draft = create_definition(key="work", document=document(), actor=actor)
    reviewed = review_draft(definition_id=draft.pk, expected_version=1, actor=actor)
    changed = save_draft(
        definition_id=draft.pk, expected_version=reviewed.version,
        document=document({"id": "new", "type": "boolean"}), actor=actor,
    )
    with pytest.raises(ConfigurationError):
        publish_draft(definition_id=draft.pk, expected_version=changed.version, actor=actor)
    assert not Revision.objects.exists()


def test_published_revision_bulk_upsert_is_rejected(actor):
    revision = publish("work", document(), actor)
    revision.document = {"changed": True}
    with pytest.raises(ConfigurationError):
        Revision.objects.bulk_create(
            [revision], update_conflicts=True,
            unique_fields=["id"], update_fields=["document"],
        )
    assert Revision.objects.get(pk=revision.pk).document == document()


def test_rules_are_revision_pinned_and_failed_update_rolls_back(actor):
    first = document({"id": "count", "type": "integer"})
    revision = publish("validated", first, actor)
    record = create_record(
        revision_id=revision.pk, values={"count": 0}, relations={}, actor=actor,
    )
    definition = revision.definition
    definition.refresh_from_db()
    draft = save_draft(
        definition_id=definition.pk, expected_version=definition.version,
        document={**first, "rules": [
            {"id": "positive", "field": "count", "op": "gt", "value": 0},
        ]}, actor=actor,
    )
    reviewed = review_draft(
        definition_id=draft.pk, expected_version=draft.version, actor=actor,
    )
    new = publish_draft(
        definition_id=draft.pk, expected_version=reviewed.version, actor=actor,
    )
    update_record(
        record_id=record.pk, expected_version=1, values={"count": -1}, relations={}, actor=actor,
    )
    validated = create_record(
        revision_id=new.pk, values={"count": 1}, relations={}, actor=actor,
    )
    with pytest.raises(ConfigurationError):
        update_record(
            record_id=validated.pk, expected_version=1, values={"count": 0}, relations={}, actor=actor,
        )
    validated.refresh_from_db()
    assert validated.version == 1
    assert validated.values == {"count": 1}
