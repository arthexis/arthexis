from django.db import models

from apps.configuration.models import ImmutableModel


class Repository(models.Model):
    provider = models.CharField(max_length=32, default="github-fixture-v1")
    external_id = models.PositiveBigIntegerField()
    name = models.CharField(max_length=200)
    enabled = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)
    poll_generation = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=16, default="unknown")
    observed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("provider", "external_id"), name="demand_repository_identity",
        )]


class Issue(models.Model):
    provider = models.CharField(max_length=32)
    external_id = models.PositiveBigIntegerField()
    repository = models.ForeignKey(Repository, on_delete=models.PROTECT)
    number = models.PositiveBigIntegerField()
    title = models.CharField(max_length=256)
    state = models.CharField(max_length=8)
    remote_updated_at = models.DateTimeField()
    payload_digest = models.CharField(max_length=64)
    conflict = models.BooleanField(default=False)
    observed_at = models.DateTimeField()
    poll_generation = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("provider", "external_id"), name="demand_issue_identity",
        )]


class Observation(ImmutableModel):
    issue = models.ForeignKey(Issue, on_delete=models.PROTECT)
    repository = models.ForeignKey(Repository, on_delete=models.PROTECT)
    source = models.CharField(max_length=16)
    result = models.CharField(max_length=16)
    payload = models.JSONField()
    payload_digest = models.CharField(max_length=64)
    observed_at = models.DateTimeField(auto_now_add=True)


class WebhookDelivery(ImmutableModel):
    repository = models.ForeignKey(Repository, on_delete=models.PROTECT)
    delivery_id = models.UUIDField(unique=True)
    digest = models.CharField(max_length=64)
    observation = models.ForeignKey(Observation, on_delete=models.PROTECT)
    received_at = models.DateTimeField(auto_now_add=True)


class PollReceipt(ImmutableModel):
    repository = models.ForeignKey(Repository, on_delete=models.PROTECT)
    generation = models.PositiveIntegerField()
    status = models.CharField(max_length=16)
    pages = models.PositiveIntegerField()
    observed = models.PositiveIntegerField()
    next_cursor = models.PositiveIntegerField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("repository", "generation"), name="demand_poll_generation",
        )]


class DemandItem(ImmutableModel):
    """Local business identity, backed by a configurable typed record."""

    record = models.OneToOneField("configuration.Record", on_delete=models.PROTECT)
    kind = models.CharField(max_length=16)
    created_at = models.DateTimeField(auto_now_add=True)


class IssueLink(ImmutableModel):
    demand = models.ForeignKey(DemandItem, on_delete=models.PROTECT, related_name="issue_links")
    issue = models.ForeignKey(Issue, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("demand", "issue"), name="demand_issue_link_unique",
        )]
