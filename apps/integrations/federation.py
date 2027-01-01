"""Opt-in federation planning foundation, with no external transport."""

from uuid import UUID

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict, local_operation

from .models import FederationIdentity, PeerConsent

SCOPES = ("product_projection",)
MAX_PEERS = 100


def _uuid(value):
    if type(value) is not UUID or value.version != 4:
        raise ConfigurationError("Random UUID required.")
    return value


def _scopes(value):
    if (type(value) is not list or len(value) > len(SCOPES)
            or any(type(item) is not str or item not in SCOPES for item in value)
            or len(set(value)) != len(value)):
        raise ConfigurationError("Unsupported federation scope.")
    return sorted(value)


def _identity_view(row):
    return {"instance_id": str(row.instance_id) if row else None,
            "initialized": row is not None, "exchange_available": False,
            "transport_available": False, "external_writes": False}


def identity(*, actor):
    with local_operation(actor=actor, operation="federation.identity.read", resource="federation"):
        return _identity_view(FederationIdentity.objects.filter(slot=1).first())


def initialize(*, actor, command_id):
    _uuid(command_id)
    with local_operation(actor=actor, operation="federation.identity.initialize", resource="federation") as auth:
        row = FederationIdentity.objects.filter(slot=1).first()
        if row is not None:
            if row.command_id != command_id or row.actor_id != auth.actor_id or row.owner_epoch != auth.owner_epoch:
                raise GovernanceConflict("Instance identity already initialized.")
            return _identity_view(row)
        return _identity_view(FederationIdentity.objects.create(command_id=command_id,
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch))


def _consent_view(row):
    return {"peer_id": str(row.peer_id), "number": row.number, "status": row.status,
            "inbound": row.inbound, "outbound": row.outbound, "digest": row.request_digest,
            "owner_epoch": row.owner_epoch, "reciprocal_verified": False, "exchange_available": False}


def consent(*, actor, instance_id, peer_id, expected_number, status, inbound, outbound, command_id):
    _uuid(instance_id)
    _uuid(peer_id)
    _uuid(command_id)
    if instance_id == peer_id or type(expected_number) is not int or not 0 <= expected_number < 2**31-1:
        raise ConfigurationError("Distinct peer and bounded revision required.")
    inbound, outbound = _scopes(inbound), _scopes(outbound)
    if (status not in ("proposed", "revoked") or
            (status == "proposed" and not (inbound or outbound)) or
            (status == "revoked" and (inbound or outbound))):
        raise ConfigurationError("Explicit scoped consent or empty revocation required.")
    fingerprint = digest({"instance": str(instance_id), "peer": str(peer_id),
        "expected_number": expected_number, "status": status, "inbound": inbound, "outbound": outbound})
    with local_operation(actor=actor, operation="federation.consent.revise", resource="federation") as auth:
        local = FederationIdentity.objects.filter(slot=1, instance_id=instance_id).first()
        if local is None:
            raise ConfigurationError("Exact local instance required.")
        namespace = OwnerState.objects.get(pk=1).context_namespace
        prior = PeerConsent.objects.filter(command_id=command_id).first()
        if prior:
            if (prior.request_digest != fingerprint or prior.actor_id != auth.actor_id
                    or prior.owner_epoch != auth.owner_epoch or prior.namespace != namespace):
                raise GovernanceConflict("Consent command conflicts.")
            return _consent_view(prior)
        latest = PeerConsent.objects.filter(identity=local, peer_id=peer_id).order_by("-number").first()
        if expected_number != (latest.number if latest else 0):
            raise GovernanceConflict("Peer consent revision changed.")
        if latest is None:
            if status == "revoked":
                raise ConfigurationError("Unknown peer consent.")
            if PeerConsent.objects.filter(identity=local).values("peer_id").distinct().count() >= MAX_PEERS:
                raise ConfigurationError("Peer registry capacity exceeded.")
        return _consent_view(PeerConsent.objects.create(identity=local, peer_id=peer_id,
            number=expected_number+1, status=status, inbound=inbound, outbound=outbound,
            command_id=command_id, request_digest=fingerprint, actor_id=auth.actor_id,
            owner_epoch=auth.owner_epoch, namespace=namespace))


def history(*, actor, peer_id, after_number=0, limit=30):
    _uuid(peer_id)
    if type(after_number) is not int or not 0 <= after_number < 2**31 or type(limit) is not int or not 1 <= limit <= 30:
        raise ConfigurationError("Bounded history required.")
    with local_operation(actor=actor, operation="federation.consent.history", resource="federation") as auth:
        namespace = OwnerState.objects.get(pk=1).context_namespace
        rows = list(PeerConsent.objects.filter(identity__slot=1, peer_id=peer_id,
            number__gt=after_number).order_by("number")[:limit+1])
        return {"revisions": [{**_consent_view(row), "current_authority":
            row.actor_id == auth.actor_id and row.owner_epoch == auth.owner_epoch and row.namespace == namespace}
            for row in rows[:limit]], "next_cursor": rows[limit-1].number if len(rows)>limit else None}
