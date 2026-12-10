from django.conf import settings
from django.db import models

from apps.configuration.models import ImmutableModel


class Release(ImmutableModel):
    sequence = models.PositiveIntegerField(unique=True)
    snapshot = models.JSONField()
    digest = models.CharField(max_length=64)
    origin = models.CharField(max_length=24)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    workflow = models.ForeignKey("workflows.WorkflowInstance", null=True, on_delete=models.PROTECT)
    previous = models.ForeignKey("self", null=True, on_delete=models.PROTECT)
    event = models.OneToOneField("events.EventEnvelope", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class RecoveryState(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    active = models.ForeignKey(Release, on_delete=models.PROTECT)
    version = models.PositiveIntegerField(default=1)
    mode = models.CharField(max_length=16, default="paused")

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="recovery_single_state"),
            models.CheckConstraint(condition=models.Q(mode__in=("paused", "enabled", "restored")),
                                   name="recovery_valid_mode"),
        ]


class Publication(ImmutableModel):
    command_id = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    snapshot = models.JSONField()
    digest = models.CharField(max_length=64)
    instance = models.OneToOneField("workflows.WorkflowInstance", on_delete=models.PROTECT)
    base = models.ForeignKey(Release, on_delete=models.PROTECT)
    base_version = models.PositiveIntegerField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    event = models.OneToOneField("events.EventEnvelope", on_delete=models.PROTECT)
