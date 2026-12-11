"""Support policy is explicit, historical and independent of runtime evidence."""

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, local_operation

from .models import ProductRelease, ReleaseSupportRevision
from .products import _int
from .releases import _command, _receipt

STATUSES = ("supported", "maintenance", "unsupported")


def _projection(row):
    return {"number": row.number, "status": row.status, "reason": row.reason,
            "digest": row.digest, "actor_id": row.actor_id, "owner_epoch": row.owner_epoch,
            "created_at": row.created_at.isoformat()}


def revise(*, actor, release_id, expected_revision, status, reason, command_id):
    """Append a policy revision; never change a deployment or release identity."""
    _int(release_id)
    _int(expected_revision, minimum=0, maximum=2**31 - 2)
    _command(command_id)
    if type(status) is not str or status not in STATUSES or type(reason) is not str or not reason.strip() or len(reason) > 240:
        raise ConfigurationError("Explicit support status and reason required.")
    fingerprint = digest({"release_id": release_id, "expected_revision": expected_revision,
                          "status": status, "reason": reason})
    with local_operation(actor=actor, operation="product.support.revise", resource=f"release:{release_id}") as auth:
        prior = _receipt(ReleaseSupportRevision, command_id, fingerprint, auth)
        if prior:
            return _projection(prior)
        release = ProductRelease.objects.filter(pk=release_id).first()
        if release is None:
            raise ConfigurationError("Unknown release.")
        latest = release.support_revisions.order_by("-number").first()
        if expected_revision != (latest.number if latest else 0):
            raise GovernanceConflict("Support policy changed; refresh.")
        product_revision = release.product.revisions.order_by("-number").first()
        if product_revision.lifecycle == "retired" and status != "unsupported":
            raise ConfigurationError("Retired products cannot declare new supported versions.")
        return _projection(ReleaseSupportRevision.objects.create(
            release=release, number=expected_revision + 1, status=status, reason=reason,
            command_id=command_id, digest=fingerprint, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch,
        ))


def inspect(*, actor, release_id, after_number=0, limit=50):
    """Return current effective support and bounded historical declarations."""
    _int(release_id)
    _int(after_number, minimum=0)
    _int(limit, maximum=100)
    with local_operation(actor=actor, operation="product.support.inspect", resource=f"release:{release_id}"):
        release = ProductRelease.objects.filter(pk=release_id).first()
        if release is None:
            raise ConfigurationError("Unknown release.")
        latest = release.support_revisions.order_by("-number").first()
        retired = release.product.revisions.order_by("-number").first().lifecycle == "retired"
        rows = list(release.support_revisions.filter(number__gt=after_number).order_by("number")[:limit + 1])
        return {"release_id": release_id, "effective_status": "unsupported" if retired else (
                    latest.status if latest else "unknown"),
                "retired_product": retired, "latest": _projection(latest) if latest else None,
                "history": [_projection(row) for row in rows[:limit]],
                "next_cursor": rows[limit - 1].number if len(rows) > limit else None}
