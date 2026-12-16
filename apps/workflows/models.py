import uuid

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


class ActionIntent(ImmutableModel):
    instance = models.ForeignKey("workflows.WorkflowInstance", on_delete=models.PROTECT)
    workflow_version = models.PositiveIntegerField()
    subject_version = models.PositiveIntegerField()
    action = models.CharField(max_length=80)
    action_version = models.PositiveIntegerField()
    effect = models.CharField(max_length=16)
    provider = models.CharField(max_length=80)
    invocation_id = models.UUIDField(default=uuid.uuid4, unique=True)
    command_id = models.UUIDField(unique=True)
    inputs = models.JSONField()
    approval_digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("instance", "workflow_version"), name="workflows_action_occurrence_unique",
        )]


class Execution(models.Model):
    intent = models.OneToOneField(ActionIntent, on_delete=models.PROTECT)
    state = models.CharField(max_length=16, default="queued")
    version = models.PositiveIntegerField(default=1)
    fence = models.PositiveIntegerField(default=0)
    lease_until = models.DateTimeField(null=True, blank=True)


class ExecutionEvent(ImmutableModel):
    execution = models.ForeignKey(Execution, on_delete=models.PROTECT, related_name="history")
    sequence = models.PositiveIntegerField()
    state = models.CharField(max_length=16)
    fence = models.PositiveIntegerField()
    reason = models.CharField(max_length=80)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    evidence = models.JSONField(default=dict)
    event = models.OneToOneField("events.EventEnvelope", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("sequence",)
        constraints = [models.UniqueConstraint(
            fields=("execution", "sequence"), name="workflows_execution_sequence_unique",
        )]


class FixtureReceipt(ImmutableModel):
    """Isolated simulated provider ledger. Not a real external receipt."""

    invocation_id = models.UUIDField(unique=True)
    provider = models.CharField(max_length=80)
    approval_digest = models.CharField(max_length=64)
    action = models.CharField(max_length=80)
    action_version = models.PositiveIntegerField()
    fence = models.PositiveIntegerField()
    status = models.CharField(max_length=16)
    result = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)


class DispatchFixtureGate(models.Model):
    """Fixture provider admission serialization, not a real fleet lock."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    serial = models.PositiveBigIntegerField(default=0)


class DispatchFixtureJob(ImmutableModel):
    invocation_id = models.UUIDField(unique=True)
    identity_digest = models.CharField(max_length=64)
    intent_digest = models.CharField(max_length=64)
    provider = models.CharField(max_length=80)
    destination = models.CharField(max_length=80)
    mode = models.CharField(max_length=32)
    fence = models.PositiveIntegerField()
    admitted = models.BooleanField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("identity_digest",), condition=models.Q(admitted=True),
            name="workflows_fixture_dispatch_identity",
        )]


class DispatchFixtureReceipt(ImmutableModel):
    job = models.ForeignKey(DispatchFixtureJob, on_delete=models.PROTECT, related_name="receipts")
    sequence = models.PositiveIntegerField()
    state = models.CharField(max_length=16)
    reason = models.CharField(max_length=48)
    heartbeat = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("job", "sequence"), name="workflows_fixture_dispatch_sequence",
        )]


class WorkflowRevisionDependency(ImmutableModel):
    parent = models.ForeignKey(WorkflowRevision, on_delete=models.PROTECT, related_name="child_pins")
    child = models.ForeignKey(WorkflowRevision, on_delete=models.PROTECT, related_name="parent_pins")

    class Meta:
        constraints = [models.UniqueConstraint(fields=("parent", "child"), name="workflow_child_pin_unique")]


class DesignerLayout(models.Model):
    definition = models.ForeignKey(WorkflowDefinition, on_delete=models.PROTECT)
    graph_digest = models.CharField(max_length=64)
    version = models.PositiveIntegerField(default=1)
    coordinates = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=("definition", "graph_digest"), name="workflow_layout_unique")]


class SimulationReceipt(ImmutableModel):
    revision = models.ForeignKey(WorkflowRevision, on_delete=models.PROTECT)
    subject = models.ForeignKey("configuration.Record", on_delete=models.PROTECT)
    subject_version = models.PositiveIntegerField()
    command_id = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    result = models.JSONField()
    result_digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    event = models.OneToOneField("events.EventEnvelope", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class TokenGroup(ImmutableModel):
    """One opened correlation group or counted iteration."""

    parent = models.ForeignKey(WorkflowInstance, on_delete=models.PROTECT, related_name="token_groups")
    node = models.SlugField(max_length=80)
    iteration = models.PositiveIntegerField()
    opened = models.OneToOneField(Transition, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("parent", "node", "iteration"), name="workflow_group_unique")]


class ChildToken(ImmutableModel):
    group = models.ForeignKey(TokenGroup, on_delete=models.PROTECT, related_name="tokens")
    name = models.SlugField(max_length=80)
    instance = models.OneToOneField(WorkflowInstance, on_delete=models.PROTECT, related_name="parent_token")

    class Meta:
        constraints = [models.UniqueConstraint(fields=("group", "name"), name="workflow_token_unique")]


class GroupSettlement(ImmutableModel):
    group = models.OneToOneField(TokenGroup, on_delete=models.PROTECT, related_name="settlement")
    transition = models.OneToOneField(Transition, on_delete=models.PROTECT)
    result = models.CharField(max_length=16)
    evidence = models.JSONField()
    digest = models.CharField(max_length=64)


class ExternalExecution(ImmutableModel):
    """Observed external task identity; never an ActionIntent or authority."""
    occurrence = models.ForeignKey(Transition, on_delete=models.PROTECT, related_name="external_executions")
    repository = models.ForeignKey("demand.Repository", on_delete=models.PROTECT)
    provider = models.CharField(max_length=32)
    node = models.CharField(max_length=80)
    task_id = models.CharField(max_length=128)
    retry_of = models.OneToOneField("FailureRecovery", null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="replacement")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("provider", "node", "task_id"), name="workflows_external_task_identity",
        )]


class ExecutionObservation(ImmutableModel):
    """Append-only owner-attested, strictly normalized external evidence."""
    execution = models.ForeignKey(ExternalExecution, on_delete=models.PROTECT, related_name="observations")
    sequence = models.PositiveIntegerField()
    document = models.JSONField()
    digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("execution", "sequence"), name="workflows_external_obs_sequence"),
            models.UniqueConstraint(fields=("execution", "digest"), name="workflows_external_obs_digest"),
        ]


class FailureRecovery(ImmutableModel):
    """Owner-reviewed correction of one failed attempt, not a provider retry."""
    failure = models.OneToOneField(ExecutionObservation, on_delete=models.PROTECT, related_name="recovery")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    correction = models.CharField(max_length=32)
    reference = models.CharField(max_length=160, blank=True)
    approval_digest = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
