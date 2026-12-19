"""Typed ReleaseTrain adapters; the domain services remain the only authority."""

from apps.governance.services import GovernanceConflict

from . import release_trains
from .product_results import BOOLEAN, HASH, ID, SHA, STRING, array, nullable, obj


def text(maximum):
    return {"type": "string", "maxLength": maximum}


def choice(*values):
    return {"type": "string", "enum": list(values)}


COMPONENT = obj(
    key=text(80), repository=text(200), repository_id=ID, pull_id=ID,
    number=ID, head=SHA, base=SHA,
    depends_on=array(obj(key=text(80), requires=choice("merge", "activation")), 32),
    activation_targets=array(text(64), 8),
)
# The domain canonicalizer enforces the schema-specific target requirement.
COMPONENT["required"].remove("activation_targets")
MANIFEST = obj(
    schema={"type": "integer", "enum": [1, 2]}, key=text(80),
    issue=obj(repository=text(200), number=ID),
    components={**array(COMPONENT, 32), "minItems": 1}, transition=text(2000),
)
CHECK = obj(id=ID, name=text(200), head=SHA, conclusion=choice(
    "success", "failure", "pending", "cancelled", "skipped", "unknown"))
CHECK_OBSERVATIONS = array(obj(
    key=text(80), head=SHA, base=SHA, captured_at=text(40), complete=BOOLEAN,
    checks=array(CHECK, 64), required_checks=array(text(200), 64),
), 32)
DECLARATION = obj(key=text(80), train_id=ID, manifest_digest=HASH, owner_epoch=ID,
                  execution_authorized=BOOLEAN)
DESCRIPTION = obj(key=text(80), manifest=MANIFEST, manifest_digest=HASH, owner_epoch=ID,
                  inspection_digest=nullable(HASH), historical=BOOLEAN, execution_authorized=BOOLEAN)
INSPECTION = obj(key=text(80), inspection_id=ID, inspection_digest=HASH, manifest_digest=HASH,
                 source_checks=choice("reported_green", "unverified"), rollout=choice("unverified"),
                 components=array(obj(key=text(80), source=STRING, ci=STRING,
                                      blockers=array(STRING, 64), activation_verified=BOOLEAN), 32),
                 execution_authorized=BOOLEAN)


def declare(*, actor, command_id, document):
    """Freeze an owner-declared manifest; no source or execution approval."""
    train = release_trains.declare(actor=actor, command_id=command_id, document=document)
    return {"key": train.key, "train_id": train.pk, "manifest_digest": train.digest,
            "owner_epoch": train.owner_epoch, "execution_authorized": False}


def describe(*, actor, key):
    """Read the immutable plan and historical inspection identity."""
    data = release_trains.describe(actor=actor, key=key)
    return {"key": data["key"], "manifest": data["manifest"], "manifest_digest": data["digest"],
            "owner_epoch": data["owner_epoch"], "inspection_digest": data["inspection_digest"],
            "historical": True, "execution_authorized": False}


def inspect(*, actor, key, expected_manifest_digest, checks):
    """Import owner-reported checks into the existing native inspection ledger."""
    plan = release_trains.describe(actor=actor, key=key)
    if expected_manifest_digest != plan["digest"]:
        raise GovernanceConflict("Release train manifest changed.")
    receipt = release_trains.inspect(actor=actor, key=key, checks=checks)
    document = receipt.document
    return {"key": key, "inspection_id": receipt.pk, "inspection_digest": receipt.digest,
            "manifest_digest": document["manifest_digest"], "source_checks": document["source_checks"],
            "rollout": document["rollout"], "execution_authorized": False,
            "components": [{"key": row["key"], "source": row["source"], "ci": row["ci"],
                            "blockers": row["blockers"],
                            "activation_verified": row.get("activation_verified", False)}
                           for row in document["components"]]}
