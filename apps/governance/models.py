import uuid

from django.conf import settings
from django.db import models

from apps.configuration.models import ImmutableModel


class OwnerState(models.Model):
    """One explicitly selected primary operator per database."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    epoch = models.PositiveBigIntegerField(default=1)
    context_namespace = models.UUIDField(default=uuid.uuid4, editable=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="governance_single_owner")
        ]


class Delegation(models.Model):
    owner_epoch = models.PositiveBigIntegerField()
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    task = models.SlugField(max_length=80)
    capabilities = models.JSONField()
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)


class ExternalAccount(models.Model):
    """Local association only; neither credential storage nor provider admission."""

    owner_epoch = models.PositiveBigIntegerField()
    provider = models.SlugField(max_length=80)
    subject = models.CharField(max_length=160)
    credential_ref = models.UUIDField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("owner_epoch", "provider", "subject"),
                name="governance_account_unique",
            )
        ]


class GovernanceEvent(ImmutableModel):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    operator = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                 on_delete=models.PROTECT, related_name="+")
    channel = models.CharField(max_length=16, default="direct")
    owner_epoch = models.PositiveBigIntegerField()
    delegation = models.ForeignKey(
        Delegation, null=True, on_delete=models.PROTECT
    )
    origin = models.CharField(max_length=24, default="authenticated")
    local_uid = models.PositiveBigIntegerField(null=True, blank=True)
    operation = models.CharField(max_length=100)
    resource = models.CharField(max_length=180)
    task = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class OperatorBinding(models.Model):
    """Explicit owner-local association of a passwordless operator to existing ingress."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    account = models.ForeignKey(ExternalAccount, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    account_version = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("user",), condition=models.Q(revoked_at__isnull=True),
                                    name="governance_operator_user_active"),
            models.UniqueConstraint(fields=("account",), condition=models.Q(revoked_at__isnull=True),
                                    name="governance_operator_account_active"),
        ]


class BrowserPairing(models.Model):
    """Single-use approval bound to the originating server-side browser session."""

    key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    binding = models.ForeignKey(OperatorBinding, on_delete=models.PROTECT)
    browser_digest = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    approved_at = models.DateTimeField(null=True, blank=True)
    consumed_at = models.DateTimeField(null=True, blank=True)
