from django.conf import settings
from django.db import models

from apps.configuration.models import ImmutableModel


class FixtureObservation(ImmutableModel):
    """Immutable simulated catalog/inventory or probe receipt, never host authority."""

    delivery_id = models.UUIDField(unique=True)
    kind = models.CharField(max_length=16)
    catalog = models.CharField(max_length=80)
    catalog_digest = models.CharField(max_length=64)
    target = models.CharField(max_length=80, blank=True)
    payload = models.JSONField()
    digest = models.CharField(max_length=64)
    observed_at = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=("kind", "catalog", "target", "-observed_at"),
                                name="deploy_fixture_stream_idx")]


class DeploymentPlan(ImmutableModel):
    command_id = models.UUIDField(unique=True)
    package = models.ForeignKey("demand.Package", on_delete=models.PROTECT)
    document = models.JSONField()
    digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    event = models.OneToOneField("events.EventEnvelope", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class PlanApproval(ImmutableModel):
    plan = models.OneToOneField(DeploymentPlan, on_delete=models.PROTECT)
    digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    event = models.OneToOneField("events.EventEnvelope", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
