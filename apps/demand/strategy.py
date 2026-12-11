"""Owner-governed strategic catalog; outcome declarations never authorize execution."""

from uuid import UUID

from apps.configuration.codec import ConfigurationError, digest
from apps.configuration.models import Revision
from apps.configuration.schema import validate_values
from apps.governance.services import GovernanceConflict, local_operation

from .models import ProductRevision, StrategicItem, StrategicProductLink, StrategicRevision
from .products import _int, _key

PARENT_KIND = {"initiative": None, "investment": "initiative", "feature": "investment", "story": "feature"}
LIFECYCLE = ("planned", "in_progress", "archived")


def _text(value, maximum):
    if type(value) is not str or not value.strip() or len(value) > maximum:
        raise ConfigurationError("Invalid strategic text.")
    return value.strip()


def _texts(values):
    if type(values) is not list or len(values) > 64:
        raise ConfigurationError("Bounded strategic criteria or constraints required.")
    result = [_text(value, 500) for value in values]
    if len(set(result)) != len(result):
        raise ConfigurationError("Duplicate strategic criterion or constraint.")
    return result


def _describe(row):
    item = row.item
    return {"item_id": item.pk, "key": item.key, "kind": item.kind, "parent_id": item.parent_id,
            "revision": row.number, "title": row.title, "outcome": row.outcome,
            "criteria": row.criteria, "constraints": row.constraints, "lifecycle": row.lifecycle,
            "product_revision_ids": list(row.product_links.order_by("product_revision_id").values_list("product_revision_id", flat=True)),
            "digest": row.digest, "actor_id": row.actor_id, "owner_epoch": row.owner_epoch,
            "metadata": row.metadata, "metadata_schema_id": row.metadata_schema_id,
            "delivery_status": "not_evaluated"}


def revise(*, actor, key, kind, parent_id, expected_revision, title, outcome, criteria,
           constraints, lifecycle, product_revision_ids, command_id, metadata=None, metadata_schema_id=None):
    """Create or append an exact revision. Hierarchy identity is stable."""
    _key(key)
    _int(expected_revision, minimum=0, maximum=2**31 - 2)
    if type(command_id) is not UUID or type(kind) is not str or kind not in PARENT_KIND:
        raise ConfigurationError("Exact command UUID and strategic kind required.")
    if parent_id is not None:
        _int(parent_id)
    if (parent_id is None) != (PARENT_KIND[kind] is None):
        raise ConfigurationError("Invalid strategic parent kind.")
    if type(lifecycle) is not str or lifecycle not in LIFECYCLE:
        raise ConfigurationError("Invalid declared lifecycle.")
    if type(product_revision_ids) is not list or len(product_revision_ids) > 100:
        raise ConfigurationError("Bounded product revision references required.")
    ids = sorted(_int(value) for value in product_revision_ids)
    if len(set(ids)) != len(ids):
        raise ConfigurationError("Duplicate product revision reference.")
    document = {"key": key, "kind": kind, "parent_id": parent_id,
                "expected_revision": expected_revision, "title": _text(title, 160),
                "outcome": _text(outcome, 4000), "criteria": _texts(criteria),
                "constraints": _texts(constraints), "lifecycle": lifecycle,
                "product_revision_ids": ids}
    if kind == "story" and not document["criteria"]:
        raise ConfigurationError("A story requires explicit acceptance criteria.")
    if metadata is None:
        metadata = {}
    if type(metadata) is not dict:
        raise ConfigurationError("Strategic metadata must be an object.")
    if metadata_schema_id is not None:
        _int(metadata_schema_id)
    with local_operation(actor=actor, operation="strategy.revise", resource=f"strategy:{key}") as auth:
        if metadata_schema_id is None:
            if metadata:
                raise ConfigurationError("Custom metadata requires a published schema.")
        else:
            schema = Revision.objects.filter(pk=metadata_schema_id).first()
            if schema is None or schema.document["kind"] != "record":
                raise ConfigurationError("Unknown strategic metadata schema.")
            if any(field["type"] == "relation" for field in schema.document["fields"]):
                raise ConfigurationError("Strategic metadata requires scalar fields.")
            metadata = validate_values(schema.document, metadata, {})
        # Empty legacy metadata retains the original command digest.
        if metadata_schema_id is not None:
            document.update(metadata=metadata, metadata_schema_id=metadata_schema_id)
        fingerprint = digest(document)
        prior = StrategicRevision.objects.filter(command_id=command_id).first()
        if prior:
            if prior.digest != fingerprint or prior.actor_id != auth.actor_id or prior.owner_epoch != auth.owner_epoch:
                raise GovernanceConflict("Strategic command identity conflicts.")
            return _describe(prior)
        item = StrategicItem.objects.filter(key=key).first()
        latest = item.revisions.order_by("-number").first() if item else None
        if expected_revision != (latest.number if latest else 0):
            raise GovernanceConflict("Strategic revision changed; refresh.")
        if item and (item.kind != kind or item.parent_id != parent_id):
            raise GovernanceConflict("Strategic identity and parent are immutable.")
        if parent_id is not None:
            parent = StrategicItem.objects.filter(pk=parent_id, kind=PARENT_KIND[kind]).first()
            if parent is None:
                raise ConfigurationError("Unknown or incompatible strategic parent.")
            parent_revision = parent.revisions.order_by("-number").first()
            if parent_revision is None or (parent_revision.lifecycle == "archived" and lifecycle != "archived"):
                raise ConfigurationError("Active work requires an available parent.")
        if ProductRevision.objects.filter(pk__in=ids).count() != len(ids):
            raise ConfigurationError("Unknown product revision reference.")
        if item is None:
            item = StrategicItem.objects.create(key=key, kind=kind, parent_id=parent_id)
        row = StrategicRevision.objects.create(
            item=item, number=expected_revision + 1, title=document["title"], outcome=document["outcome"],
            criteria=document["criteria"], constraints=document["constraints"], lifecycle=lifecycle,
            metadata=metadata, metadata_schema_id=metadata_schema_id,
            command_id=command_id, digest=fingerprint, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch,
        )
        for revision_id in ids:
            StrategicProductLink.objects.create(revision=row, product_revision_id=revision_id)
        return _describe(row)


def describe(*, actor, key, revision=None):
    _key(key)
    if revision is not None:
        _int(revision)
    with local_operation(actor=actor, operation="strategy.describe", resource=f"strategy:{key}"):
        rows = StrategicRevision.objects.filter(item__key=key)
        if revision is not None:
            rows = rows.filter(number=revision)
        row = rows.order_by("-number").first()
        if row is None:
            raise ConfigurationError("Unknown strategic revision.")
        return _describe(row)


def list_items(*, actor, after_id=0, limit=50):
    """Enumerate all identities, including archived items, in bounded pages."""
    _int(after_id, minimum=0)
    _int(limit, maximum=100)
    with local_operation(actor=actor, operation="strategy.list", resource="strategy"):
        rows = list(StrategicItem.objects.filter(pk__gt=after_id).order_by("pk")[:limit + 1])
        items = []
        for item in rows[:limit]:
            latest = item.revisions.order_by("-number").values("number", "title", "lifecycle", "digest").first()
            if latest is None:
                raise GovernanceConflict("Strategic identity lacks a revision.")
            items.append({"item_id": item.pk, "key": item.key, "kind": item.kind, "parent_id": item.parent_id, **latest})
        return {"items": items, "next_cursor": rows[limit - 1].pk if len(rows) > limit else None}
