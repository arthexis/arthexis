"""Bounded owner-governed product catalog. No external side effects."""

import re
from uuid import UUID

from apps.configuration.codec import ConfigurationError, digest
from apps.configuration.models import Revision
from apps.configuration.schema import validate_values
from apps.governance.services import GovernanceConflict, local_operation

from .models import Product, ProductComponent, ProductRevision, Repository, RepositoryRetirement

KEY = re.compile(r"[a-z][a-z0-9_-]{0,79}")
LIFECYCLES = {"planned", "active", "maintenance", "retired"}
COMPONENT_ROLES = ("core", "supporting", "optional")
MAX_ID = 2**53 - 1


def _key(value):
    if type(value) is not str or KEY.fullmatch(value) is None:
        raise ConfigurationError("Invalid catalog key.")
    return value


def _int(value, *, minimum=1, maximum=MAX_ID):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ConfigurationError("Invalid bounded integer.")
    return value


def _document(name, lifecycle, components, metadata):
    if type(name) is not str or not name.strip() or len(name) > 160:
        raise ConfigurationError("Invalid product name.")
    if type(lifecycle) is not str or lifecycle not in LIFECYCLES:
        raise ConfigurationError("Invalid lifecycle.")
    if type(components) is not list or len(components) > 200:
        raise ConfigurationError("Provide bounded component mappings.")
    normalized = {}
    for item in components:
        if type(item) is not dict or item.keys() not in (
                {"key", "repository_id"}, {"key", "repository_id", "role", "purpose"}):
            raise ConfigurationError("Invalid component mapping.")
        key = _key(item["key"])
        if key in normalized:
            raise ConfigurationError("Duplicate component key.")
        component = {"key": key, "repository_id": _int(item["repository_id"])}
        if "role" in item:
            role, purpose = item["role"], item["purpose"]
            if (type(role) is not str or role not in COMPONENT_ROLES
                    or type(purpose) is not str or not purpose.strip() or len(purpose) > 240):
                raise ConfigurationError("Invalid component role or purpose.")
            component.update(role=role, purpose=purpose.strip())
        normalized[key] = component
    if type(metadata) is not dict:
        raise ConfigurationError("Catalog metadata must be an object.")
    return {
        "name": name.strip(), "lifecycle": lifecycle, "metadata": metadata,
        "components": [normalized[k] for k in sorted(normalized)],
    }


def _describe(revision):
    components = []
    for row in revision.components.order_by("key"):
        item = {"key": row.key, "repository_id": row.repository_id}
        if row.role:
            item.update(role=row.role, purpose=row.purpose)
        components.append(item)
    return {
        "product_id": revision.product_id, "key": revision.product.key,
        "revision": revision.number, "name": revision.name,
        "lifecycle": revision.lifecycle, "metadata": revision.metadata, "metadata_schema_id": revision.metadata_schema_id,
        "components": components,
        "digest": revision.digest, "owner_epoch": revision.owner_epoch,
    }


def revise(*, actor, key, expected_revision, command_id, name, lifecycle, components, metadata, metadata_schema_id=None):
    """Create or append a catalog revision, using exact optimistic and replay checks."""
    key = _key(key)
    _int(expected_revision, minimum=0, maximum=2**31 - 2)
    if not isinstance(command_id, UUID):
        raise ConfigurationError("Command UUID required.")
    doc = _document(name, lifecycle, components, metadata)
    if metadata_schema_id is not None:
        _int(metadata_schema_id)
    with local_operation(actor=actor, operation="product.revise", resource=f"product:{key}") as authority:
        if metadata_schema_id is None:
            # Minimal built-in metadata for simple products; custom fields need
            # an explicitly pinned published scalar record schema.
            if metadata.keys() - {"kind"} or ("kind" in metadata and (
                    type(metadata["kind"]) is not str or not 1 <= len(metadata["kind"]) <= 80)):
                raise ConfigurationError("Custom metadata requires a published schema.")
        else:
            schema = Revision.objects.filter(pk=metadata_schema_id).first()
            if schema is None or schema.document["kind"] != "record":
                raise ConfigurationError("Unknown product metadata record schema.")
            if any(field["type"] == "relation" for field in schema.document["fields"]):
                raise ConfigurationError("Product metadata supports scalar schemas only.")
            doc["metadata"] = validate_values(schema.document, metadata, {})
        request_digest = digest({"key": key, "expected_revision": expected_revision,
                                 "metadata_schema_id": metadata_schema_id, **doc})
        receipt = ProductRevision.objects.filter(command_id=command_id).first()
        if receipt is not None:
            if (receipt.digest != request_digest or receipt.actor_id != authority.actor_id
                    or receipt.owner_epoch != authority.owner_epoch):
                raise GovernanceConflict("Command identity is bound to different evidence or authority.")
            return _describe(receipt)
        product = Product.objects.filter(key=key).first()
        latest = product.revisions.order_by("-number").first() if product else None
        if expected_revision != (latest.number if latest else 0):
            raise GovernanceConflict("Product revision changed; refresh.")
        ids = {item["repository_id"] for item in doc["components"]}
        if Repository.objects.filter(pk__in=ids).count() != len(ids):
            raise ConfigurationError("Unknown repository; register before linking.")
        if (Repository.objects.filter(pk__in=ids, status="retired").exists()
                or RepositoryRetirement.objects.filter(repository_id__in=ids).exists()):
            raise ConfigurationError("Retiring or retired repository cannot be linked.")
        if product is None:
            product = Product.objects.create(key=key)
        revision = ProductRevision.objects.create(
            product=product, number=expected_revision + 1, name=doc["name"],
            lifecycle=doc["lifecycle"], metadata=doc["metadata"], metadata_schema_id=metadata_schema_id,
            command_id=command_id,
            digest=request_digest, actor_id=authority.actor_id, owner_epoch=authority.owner_epoch,
        )
        for component in doc["components"]:
            ProductComponent.objects.create(revision=revision, **component)
        return _describe(revision)


def describe(*, actor, key, revision=None):
    """Read an exact or latest catalog revision; never resolve deployment state."""
    key = _key(key)
    if revision is not None:
        _int(revision)
    with local_operation(actor=actor, operation="product.describe", resource=f"product:{key}"):
        rows = ProductRevision.objects.filter(product__key=key)
        if revision is not None:
            rows = rows.filter(number=revision)
        result = rows.order_by("-number").first()
        if result is None:
            raise ConfigurationError("Unknown product revision.")
        return _describe(result)


def list_products(*, actor, after_id=0, limit=50):
    """Enumerate all product identities, including retired products, by stable cursor."""
    _int(after_id, minimum=0)
    _int(limit, maximum=100)
    with local_operation(actor=actor, operation="product.list", resource="products"):
        rows = list(Product.objects.filter(pk__gt=after_id).order_by("pk")[:limit + 1])
        results = []
        for product in rows[:limit]:
            latest = product.revisions.order_by("-number").values("number", "name", "lifecycle", "digest").first()
            if latest is None:
                raise GovernanceConflict("Product identity lacks its catalog revision.")
            results.append({"product_id": product.pk, "key": product.key, **latest})
        return {"products": results, "next_cursor": rows[limit - 1].pk if len(rows) > limit else None}
