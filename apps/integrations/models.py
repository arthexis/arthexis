"""Federation foundation; no transport or external authority."""

import uuid

from django.conf import settings
from django.db import models

from apps.configuration.models import ImmutableModel


class FederationIdentity(ImmutableModel):
    """Explicit singleton identity independent of the current owner epoch."""

    slot = models.PositiveSmallIntegerField(default=1, unique=True, editable=False)
    instance_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    command_id = models.UUIDField(unique=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(slot=1), name="integration_federation_single_identity")]


class PeerConsent(ImmutableModel):
    """Local consent only; neither authentication nor proof of reciprocal trust."""

    identity = models.ForeignKey(FederationIdentity, on_delete=models.PROTECT)
    peer_id = models.UUIDField()
    number = models.PositiveIntegerField()
    status = models.CharField(max_length=12)
    inbound = models.JSONField()
    outbound = models.JSONField()
    command_id = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    namespace = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("identity", "peer_id", "number"), name="integration_peer_consent_revision"),
            models.CheckConstraint(condition=models.Q(status__in=("proposed", "revoked")), name="integration_peer_consent_status"),
        ]
