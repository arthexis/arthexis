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


class LocalOperationApproval(ImmutableModel):
    """Exact owner confirmation for a bounded local adapter; not provider authority."""

    command_id = models.UUIDField(unique=True)
    operation = models.CharField(max_length=100)
    arguments_digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    namespace = models.UUIDField()
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class LocalOperationReceipt(ImmutableModel):
    """Atomic local execution result, never evidence of external dispatch."""

    approval = models.OneToOneField(LocalOperationApproval, on_delete=models.PROTECT)
    result = models.JSONField()
    result_digest = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
