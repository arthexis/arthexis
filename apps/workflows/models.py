from django.conf import settings
from django.db import models

from apps.configuration.models import ImmutableModel


class WorkflowDefinition(models.Model):
    key = models.SlugField(max_length=80, unique=True)
    draft = models.JSONField()
    version = models.PositiveIntegerField(default=1)
    latest_revision = models.PositiveIntegerField(default=0)
    reviewed_digest = models.CharField(max_length=64, blank=True)
    reviewed_epoch = models.PositiveBigIntegerField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.PROTECT, related_name="+",
    )


class WorkflowRevision(ImmutableModel):
    definition = models.ForeignKey(WorkflowDefinition, on_delete=models.PROTECT)
    number = models.PositiveIntegerField()
    graph = models.JSONField()
    digest = models.CharField(max_length=64)
    subject_revision = models.ForeignKey("configuration.Revision", on_delete=models.PROTECT)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+",
    )
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+",
    )
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("definition", "number"), name="workflows_revision_unique",
            )
        ]


class WorkflowInstance(models.Model):
    revision = models.ForeignKey(WorkflowRevision, on_delete=models.PROTECT)
    subject = models.ForeignKey("configuration.Record", on_delete=models.PROTECT)
    step = models.SlugField(max_length=80)
    status = models.CharField(max_length=16)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)


class Transition(ImmutableModel):
    """Append-only committed command receipt, including the start occurrence."""

    instance = models.ForeignKey(
        WorkflowInstance, on_delete=models.PROTECT, related_name="transitions",
    )
    revision = models.ForeignKey(WorkflowRevision, on_delete=models.PROTECT)
    sequence = models.PositiveIntegerField()
    command_id = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    approval_digest = models.CharField(max_length=64, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    subject_version = models.PositiveIntegerField()
    source_step = models.SlugField(max_length=80, blank=True)
    target_step = models.SlugField(max_length=80)
    outcome = models.SlugField(max_length=80)
    status = models.CharField(max_length=16)
    event = models.OneToOneField("events.EventEnvelope", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("sequence",)
        constraints = [
            models.UniqueConstraint(
                fields=("instance", "sequence"), name="workflows_transition_unique",
            )
        ]
