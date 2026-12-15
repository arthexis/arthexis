from django.conf import settings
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


class WorkspacePolicy(models.Model):
    """One local procedural capacity policy, not provider admission."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    limit = models.PositiveSmallIntegerField(default=3)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="demand_workspace_singleton"),
            models.CheckConstraint(condition=models.Q(limit__gte=1, limit__lte=100),
                                   name="demand_workspace_limit"),
        ]


class WorkspaceEntry(ImmutableModel):
    """Explicitly select a workflow for a demand record, not latest-by-date."""

    demand = models.OneToOneField(DemandItem, on_delete=models.PROTECT)
    workflow = models.OneToOneField("workflows.WorkflowInstance", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class Dependency(models.Model):
    demand = models.ForeignKey(DemandItem, on_delete=models.PROTECT, related_name="prerequisites")
    prerequisite = models.ForeignKey(DemandItem, on_delete=models.PROTECT, related_name="dependents")
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("demand", "prerequisite"), name="demand_dependency_unique"),
            models.CheckConstraint(condition=~models.Q(demand=models.F("prerequisite")),
                                   name="demand_dependency_not_self"),
        ]


class Reservation(models.Model):
    demand = models.ForeignKey(DemandItem, on_delete=models.PROTECT)
    command_id = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    override_reason = models.CharField(max_length=240, blank=True)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    released_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("demand",), condition=models.Q(released_at__isnull=True),
            name="demand_one_active_reservation",
        )]


class WorkspaceEvent(ImmutableModel):
    sequence = models.PositiveIntegerField(unique=True)
    operation = models.CharField(max_length=48)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    evidence = models.JSONField()
    event = models.OneToOneField("events.EventEnvelope", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class PullRequest(models.Model):
    repository = models.ForeignKey(Repository, on_delete=models.PROTECT)
    external_id = models.PositiveBigIntegerField(unique=True)
    number = models.PositiveBigIntegerField()
    latest = models.ForeignKey("PullObservation", null=True, on_delete=models.PROTECT, related_name="+")
    conflict = models.BooleanField(default=False)
    # Compact authenticated metadata, separate from check/review fixture evidence.
    live_projection = models.JSONField(default=dict)
    live_observed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("repository", "number"), name="demand_pull_number_unique",
        )]


class PullObservation(ImmutableModel):
    pull = models.ForeignKey(PullRequest, on_delete=models.PROTECT)
    delivery_id = models.UUIDField(unique=True)
    payload = models.JSONField()
    digest = models.CharField(max_length=64)
    source_time = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True)
    result = models.CharField(max_length=16)


class Package(models.Model):
    demand = models.ForeignKey(DemandItem, on_delete=models.PROTECT)
    record = models.OneToOneField("configuration.Record", on_delete=models.PROTECT)
    version = models.PositiveIntegerField(default=1)


class PackageLine(ImmutableModel):
    package = models.ForeignKey(Package, on_delete=models.PROTECT, related_name="lines")
    record = models.OneToOneField("configuration.Record", on_delete=models.PROTECT)


class PackagePull(ImmutableModel):
    line = models.ForeignKey(PackageLine, on_delete=models.PROTECT, related_name="pull_links")
    pull = models.ForeignKey(PullRequest, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("line", "pull"), name="demand_package_pull_unique")]


class PackageDecision(ImmutableModel):
    package = models.ForeignKey(Package, on_delete=models.PROTECT, related_name="decisions")
    sequence = models.PositiveIntegerField()
    kind = models.CharField(max_length=16)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    evidence = models.JSONField()
    evidence_digest = models.CharField(max_length=64)
    event = models.OneToOneField("events.EventEnvelope", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("package", "sequence"), name="demand_package_decision_unique")]


class Product(ImmutableModel):
    """Stable product identity, independent of repository and release identities."""

    key = models.SlugField(max_length=80, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)


class ProductRevision(ImmutableModel):
    """Owner-authored catalog revision; never a release or deployment claim."""

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="revisions")
    number = models.PositiveIntegerField()
    name = models.CharField(max_length=160)
    lifecycle = models.CharField(max_length=16)
    metadata = models.JSONField(default=dict)
    metadata_schema = models.ForeignKey("configuration.Revision", null=True, blank=True, on_delete=models.PROTECT)
    command_id = models.UUIDField(unique=True)
    digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("product", "number"), name="demand_product_revision_unique"),
            models.CheckConstraint(condition=models.Q(lifecycle__in=("planned", "active", "maintenance", "retired")),
                                   name="demand_product_lifecycle"),
        ]


class ProductComponent(ImmutableModel):
    """Revision-pinned mapping; a repository can serve multiple products."""

    revision = models.ForeignKey(ProductRevision, on_delete=models.PROTECT, related_name="components")
    key = models.SlugField(max_length=80)
    repository = models.ForeignKey(Repository, on_delete=models.PROTECT)
    role = models.CharField(max_length=16, blank=True, default="")
    purpose = models.CharField(max_length=240, blank=True, default="")

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("revision", "key"), name="demand_product_component_unique",
        )]


class ProductRelease(ImmutableModel):
    """Declared release identity pinned to a catalog revision, not deployment."""

    revision = models.ForeignKey(ProductRevision, on_delete=models.PROTECT)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    version = models.CharField(max_length=80)
    command_id = models.UUIDField(unique=True)
    digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("product", "version"), name="demand_product_release_unique",
        )]


class ReleaseArtifact(ImmutableModel):
    """Content-addressed artifact declaration and exact accepted source lineage."""

    release = models.ForeignKey(ProductRelease, on_delete=models.PROTECT, related_name="artifacts")
    component = models.ForeignKey(ProductComponent, on_delete=models.PROTECT)
    key = models.SlugField(max_length=80)
    sha256 = models.CharField(max_length=64)
    source_revision = models.CharField(max_length=40)
    package_decision = models.ForeignKey(PackageDecision, on_delete=models.PROTECT)
    pull_observation = models.ForeignKey(PullObservation, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("release", "component", "key"), name="demand_release_artifact_unique",
        )]


class ReleaseInstallation(ImmutableModel):
    """Intended installation from an existing plan; observations remain provider-owned."""

    artifact = models.ForeignKey(ReleaseArtifact, on_delete=models.PROTECT, related_name="installations")
    plan = models.ForeignKey("deployments.DeploymentPlan", on_delete=models.PROTECT)
    target = models.CharField(max_length=80)
    command_id = models.UUIDField(unique=True)
    digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("artifact", "plan", "target"), name="demand_release_installation_unique",
        )]


class ReleaseSupportRevision(ImmutableModel):
    """Owner-declared support policy history, independent of deployment state."""

    release = models.ForeignKey(ProductRelease, on_delete=models.PROTECT, related_name="support_revisions")
    number = models.PositiveIntegerField()
    status = models.CharField(max_length=16)
    reason = models.CharField(max_length=240)
    command_id = models.UUIDField(unique=True)
    digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("release", "number"), name="demand_release_support_unique"),
            models.CheckConstraint(condition=models.Q(status__in=("supported", "maintenance", "unsupported")),
                                   name="demand_release_support_status"),
        ]


class ProductOperationApproval(ImmutableModel):
    """Explicit local owner confirmation, never an external provider grant."""

    command_id = models.UUIDField(unique=True)
    operation = models.CharField(max_length=80)
    arguments_digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    namespace = models.UUIDField()
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class StrategicItem(ImmutableModel):
    """Stable strategic identity; never a workflow or execution authority."""

    key = models.SlugField(max_length=80, unique=True)
    kind = models.CharField(max_length=16)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(
            condition=models.Q(kind__in=("initiative", "investment", "feature", "story")),
            name="demand_strategic_item_kind",
        )]


class StrategicRevision(ImmutableModel):
    """Versioned intended outcome; declared progress is not acceptance evidence."""

    item = models.ForeignKey(StrategicItem, on_delete=models.PROTECT, related_name="revisions")
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=160)
    outcome = models.TextField()
    criteria = models.JSONField(default=list)
    constraints = models.JSONField(default=list)
    lifecycle = models.CharField(max_length=16)
    metadata = models.JSONField(default=dict)
    metadata_schema = models.ForeignKey("configuration.Revision", null=True, blank=True, on_delete=models.PROTECT)
    command_id = models.UUIDField(unique=True)
    digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("item", "number"), name="demand_strategic_revision_unique"),
            models.CheckConstraint(condition=models.Q(lifecycle__in=("planned", "in_progress", "archived")),
                                   name="demand_strategic_revision_lifecycle"),
        ]


class StrategicProductLink(ImmutableModel):
    """Many-to-many exact product revision references, not duplicated product state."""

    revision = models.ForeignKey(StrategicRevision, on_delete=models.PROTECT, related_name="product_links")
    product_revision = models.ForeignKey(ProductRevision, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("revision", "product_revision"), name="demand_strategic_product_link_unique",
        )]


class StrategicLinkSet(ImmutableModel):
    """Reviewed replacement of exact strategic revision relationships."""

    revision = models.ForeignKey(StrategicRevision, on_delete=models.PROTECT, related_name="link_sets")
    number = models.PositiveIntegerField()
    reason = models.CharField(max_length=240)
    command_id = models.UUIDField(unique=True)
    digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("revision", "number"), name="demand_strategic_linkset_unique",
        )]


class StrategicLink(ImmutableModel):
    """Typed, referentially protected links; shared work has one native identity."""

    link_set = models.ForeignKey(StrategicLinkSet, on_delete=models.PROTECT, related_name="links")
    kind = models.CharField(max_length=24)
    target_id = models.PositiveBigIntegerField()
    repository = models.ForeignKey(Repository, null=True, blank=True, on_delete=models.PROTECT)
    component = models.ForeignKey(ProductComponent, null=True, blank=True, on_delete=models.PROTECT)
    demand = models.ForeignKey(DemandItem, null=True, blank=True, on_delete=models.PROTECT)
    issue = models.ForeignKey(Issue, null=True, blank=True, on_delete=models.PROTECT)
    pull = models.ForeignKey(PullRequest, null=True, blank=True, on_delete=models.PROTECT)
    package = models.ForeignKey(Package, null=True, blank=True, on_delete=models.PROTECT)
    package_decision = models.ForeignKey(PackageDecision, null=True, blank=True, on_delete=models.PROTECT)
    release = models.ForeignKey(ProductRelease, null=True, blank=True, on_delete=models.PROTECT)
    artifact = models.ForeignKey(ReleaseArtifact, null=True, blank=True, on_delete=models.PROTECT)
    pull_observation = models.ForeignKey(PullObservation, null=True, blank=True, on_delete=models.PROTECT)
    prerequisite = models.ForeignKey(StrategicRevision, null=True, blank=True, on_delete=models.PROTECT)

    slice = models.ForeignKey("demand.PackageLine", null=True, blank=True, on_delete=models.PROTECT)
    workflow = models.ForeignKey("workflows.WorkflowInstance", null=True, blank=True, on_delete=models.PROTECT)
    workflow_revision = models.ForeignKey("workflows.WorkflowRevision", null=True, blank=True, on_delete=models.PROTECT)
    transition = models.ForeignKey("workflows.Transition", null=True, blank=True, on_delete=models.PROTECT)
    simulation = models.ForeignKey("workflows.SimulationReceipt", null=True, blank=True, on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("link_set", "kind", "target_id"), name="demand_strategic_link_unique"),
            models.CheckConstraint(condition=(
                models.Q(kind="repository", repository__isnull=False, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="component", repository__isnull=True, component__isnull=False, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="demand", repository__isnull=True, component__isnull=True, demand__isnull=False, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="issue", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=False, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="pull", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=False, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="package", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=False, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="package_decision", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=False, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="release", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=False, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="artifact", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=False, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="pull_observation", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=False, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="prerequisite", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=False, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="slice", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=False, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="workflow", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=False, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="workflow_revision", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=False, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="transition", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=False, simulation__isnull=True) |
                models.Q(kind="simulation", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=False)
            ), name="demand_strategic_link_one_target"),
            models.CheckConstraint(condition=(
                models.Q(kind="repository", target_id=models.F("repository")) |
                models.Q(kind="component", target_id=models.F("component")) |
                models.Q(kind="demand", target_id=models.F("demand")) |
                models.Q(kind="issue", target_id=models.F("issue")) |
                models.Q(kind="pull", target_id=models.F("pull")) |
                models.Q(kind="package", target_id=models.F("package")) |
                models.Q(kind="package_decision", target_id=models.F("package_decision")) |
                models.Q(kind="release", target_id=models.F("release")) |
                models.Q(kind="artifact", target_id=models.F("artifact")) |
                models.Q(kind="pull_observation", target_id=models.F("pull_observation")) |
                models.Q(kind="prerequisite", target_id=models.F("prerequisite")) |
                models.Q(kind="slice", target_id=models.F("slice")) |
                models.Q(kind="workflow", target_id=models.F("workflow")) |
                models.Q(kind="workflow_revision", target_id=models.F("workflow_revision")) |
                models.Q(kind="transition", target_id=models.F("transition")) |
                models.Q(kind="simulation", target_id=models.F("simulation"))
            ), name="demand_strategic_link_target_match"),
        ]


class StrategicAcceptance(ImmutableModel):
    """Explicit owner decision pinned to intended outcome and evidence snapshot."""

    link_set = models.ForeignKey(StrategicLinkSet, on_delete=models.PROTECT, related_name="acceptances")
    command_id = models.UUIDField(unique=True)
    evidence = models.JSONField()
    evidence_digest = models.CharField(max_length=64)
    request_digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class DependencySnapshot(ImmutableModel):
    """Sealed local observation, never a claim of global repository coverage."""

    number = models.PositiveIntegerField(unique=True)
    command_id = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    digest = models.CharField(max_length=64)
    node_count = models.PositiveIntegerField()
    edge_count = models.PositiveIntegerField()
    work_count = models.PositiveIntegerField(default=0)
    seal_version = models.PositiveSmallIntegerField(default=1)
    freshness_days = models.PositiveSmallIntegerField(default=7)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class DependencyNode(ImmutableModel):
    snapshot = models.ForeignKey(DependencySnapshot, on_delete=models.PROTECT, related_name="nodes")
    key = models.CharField(max_length=100)
    kind = models.CharField(max_length=16)
    repository = models.ForeignKey(Repository, null=True, on_delete=models.PROTECT)
    component = models.ForeignKey(ProductComponent, null=True, on_delete=models.PROTECT)
    strategic_revision = models.ForeignKey(StrategicRevision, null=True, on_delete=models.PROTECT)
    observation = models.JSONField()
    digest = models.CharField(max_length=64)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("snapshot", "key"), name="demand_graph_node_unique"),
            models.CheckConstraint(condition=(
                models.Q(kind="repository", repository__isnull=False, component__isnull=True, strategic_revision__isnull=True)
                | models.Q(kind="component", repository__isnull=True, component__isnull=False, strategic_revision__isnull=True)
                | models.Q(kind="strategy", repository__isnull=True, component__isnull=True, strategic_revision__isnull=False)
            ), name="demand_graph_node_identity"),
        ]


class DependencyEdge(ImmutableModel):
    """Consumer depends on supplier; evidence is a declaration, not admission."""

    snapshot = models.ForeignKey(DependencySnapshot, on_delete=models.PROTECT, related_name="edges")
    consumer = models.ForeignKey(DependencyNode, on_delete=models.PROTECT, related_name="dependencies")
    supplier = models.ForeignKey(DependencyNode, on_delete=models.PROTECT, related_name="dependents")
    kind = models.CharField(max_length=24)
    evidence = models.JSONField()
    digest = models.CharField(max_length=64)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("snapshot", "consumer", "supplier", "kind", "digest"), name="demand_graph_edge_unique",
        )]


class DependencyWork(ImmutableModel):
    """Sealed membership of native work, including items with no strategic links."""

    snapshot = models.ForeignKey(DependencySnapshot, on_delete=models.PROTECT, related_name="work")
    repository = models.ForeignKey(Repository, on_delete=models.PROTECT)
    kind = models.CharField(max_length=8)
    issue = models.ForeignKey(Issue, null=True, on_delete=models.PROTECT)
    pull = models.ForeignKey(PullRequest, null=True, on_delete=models.PROTECT)
    native_id = models.PositiveBigIntegerField()
    observation = models.JSONField()
    digest = models.CharField(max_length=64)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("snapshot", "kind", "native_id"), name="demand_graph_work_unique"),
            models.CheckConstraint(condition=(
                models.Q(kind="issue", issue__isnull=False, pull__isnull=True, native_id=models.F("issue_id"))
                | models.Q(kind="pull", issue__isnull=True, pull__isnull=False, native_id=models.F("pull_id"))
            ), name="demand_graph_work_identity"),
        ]


class PortfolioPolicy(ImmutableModel):
    """Owner-selected scoring weights and axes, retained by version."""

    number = models.PositiveIntegerField(unique=True)
    document = models.JSONField()
    digest = models.CharField(max_length=64)
    command_id = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class PortfolioSnapshot(ImmutableModel):
    """Sealed local analysis scope; not an assertion of external crawl completeness."""

    number = models.PositiveIntegerField(unique=True)
    graph = models.ForeignKey(DependencySnapshot, on_delete=models.PROTECT)
    policy = models.ForeignKey(PortfolioPolicy, on_delete=models.PROTECT)
    digest = models.CharField(max_length=64)
    command_id = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    repository_count = models.PositiveIntegerField()
    investment_count = models.PositiveIntegerField()
    workspace_evidence = models.JSONField(default=dict)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class PortfolioPartition(ImmutableModel):
    """One repository per local census, including zero-work and unavailable rows."""

    snapshot = models.ForeignKey(PortfolioSnapshot, on_delete=models.PROTECT, related_name="partitions")
    repository = models.ForeignKey(Repository, on_delete=models.PROTECT)
    document = models.JSONField()
    digest = models.CharField(max_length=64)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("snapshot", "repository"), name="demand_portfolio_partition_unique",
        )]


class PortfolioAssessment(ImmutableModel):
    """Explicit owner assessment of a pinned investment revision; unknown stays null."""

    snapshot = models.ForeignKey(PortfolioSnapshot, on_delete=models.PROTECT, related_name="assessments")
    revision = models.ForeignKey(StrategicRevision, on_delete=models.PROTECT)
    document = models.JSONField()
    digest = models.CharField(max_length=64)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("snapshot", "revision"), name="demand_portfolio_assessment_unique",
        )]


class PortfolioCensusPage(ImmutableModel):
    """Owner-reviewed immutable pages of a supplied provider census fixture."""

    census_id = models.UUIDField()
    snapshot = models.ForeignKey(PortfolioSnapshot, on_delete=models.PROTECT)
    number = models.PositiveIntegerField()
    expected_total = models.PositiveIntegerField()
    final = models.BooleanField()
    previous_digest = models.CharField(max_length=64)
    entries = models.JSONField()
    digest = models.CharField(max_length=64)
    command_id = models.UUIDField(unique=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("census_id", "number"), name="demand_portfolio_census_page_unique",
        )]


class PortfolioWorkEstimate(ImmutableModel):
    """Owner-reviewed effort and readiness for one sealed native work identity."""

    snapshot = models.ForeignKey(PortfolioSnapshot, on_delete=models.PROTECT, related_name="work_estimates")
    work = models.ForeignKey(DependencyWork, on_delete=models.PROTECT)
    number = models.PositiveIntegerField()
    document = models.JSONField()
    digest = models.CharField(max_length=64)
    command_id = models.UUIDField(unique=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("snapshot", "work", "number"), name="demand_portfolio_work_estimate_unique",
        )]


class FeedbackQuota(models.Model):
    """Private serialization row for bounded daily fixture intake."""

    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    day = models.DateField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=("product", "day"), name="demand_feedback_quota_day")]


class FeedbackCohort(ImmutableModel):
    """Structured diagnostic category; not proof that all reports share a cause."""

    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    release = models.ForeignKey(ProductRelease, on_delete=models.PROTECT)
    component = models.ForeignKey(ProductComponent, on_delete=models.PROTECT)
    kind = models.CharField(max_length=16)
    code = models.CharField(max_length=32)
    fingerprint = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)


class FeedbackReceipt(ImmutableModel):
    cohort = models.ForeignKey(FeedbackCohort, on_delete=models.PROTECT, related_name="receipts")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    reporter_digest = models.CharField(max_length=64)
    event_id = models.UUIDField()
    receipt_id = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    severity = models.CharField(max_length=12)
    observed_at = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("product", "reporter_digest", "event_id"),
                                               name="demand_feedback_event_unique")]
        indexes = [models.Index(fields=("product", "received_at"), name="demand_feedback_daily_idx"),
                   models.Index(fields=("product", "reporter_digest", "received_at"), name="demand_feedback_reporter_idx")]


class FeedbackText(models.Model):
    """Private minimal text, independently erasable; never an Admin CRUD surface."""

    receipt = models.OneToOneField(FeedbackReceipt, on_delete=models.PROTECT, related_name="text")
    summary = models.CharField(max_length=240)
    expires_at = models.DateTimeField()


class FeedbackTriage(ImmutableModel):
    reviewed_through = models.ForeignKey(FeedbackReceipt, on_delete=models.PROTECT)
    cohort = models.ForeignKey(FeedbackCohort, on_delete=models.PROTECT, related_name="triage")
    number = models.PositiveIntegerField()
    status = models.CharField(max_length=16)
    demand = models.ForeignKey(DemandItem, null=True, on_delete=models.PROTECT)
    issue = models.ForeignKey(Issue, null=True, on_delete=models.PROTECT)
    reason = models.CharField(max_length=240)
    command_id = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("cohort", "number"), name="demand_feedback_triage_number")]


class FeedbackErasure(ImmutableModel):
    receipt = models.OneToOneField(FeedbackReceipt, on_delete=models.PROTECT)
    command_id = models.UUIDField(unique=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class InventoryImport(ImmutableModel):
    """Owner-imported snapshot; never authenticated provider evidence."""

    digest = models.CharField(max_length=64, unique=True)
    document = models.JSONField()
    counts = models.JSONField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class RepositoryActivity(ImmutableModel):
    """Owner-imported GitHub activity, never execution or change authority."""

    repository = models.ForeignKey(Repository, on_delete=models.PROTECT)
    captured_at = models.DateTimeField()
    document = models.JSONField()
    digest = models.CharField(max_length=64, unique=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()

    class Meta:
        indexes = [models.Index(fields=("repository", "-captured_at"), name="demand_repo_activity_time")]
        constraints = [models.UniqueConstraint(fields=("repository", "captured_at"),
                                                name="demand_repo_activity_snapshot")]


class RepositoryDeployment(ImmutableModel):
    """Imported terminal deployment receipt, not a current runtime assertion."""

    repository = models.ForeignKey(Repository, on_delete=models.PROTECT)
    target = models.CharField(max_length=64)
    request_id = models.CharField(max_length=32)
    finished_at = models.DateTimeField()
    succeeded = models.BooleanField()
    document = models.JSONField()
    digest = models.CharField(max_length=64, unique=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=("target", "request_id"),
                                                name="demand_repo_deploy_receipt")]
        indexes = [models.Index(fields=("repository", "-finished_at"), name="demand_repo_deploy_time")]


class Drive(ImmutableModel):
    """Stable owner-governed interactive work context, not execution authority."""

    key = models.UUIDField(unique=True)
    story = models.ForeignKey(StrategicItem, on_delete=models.PROTECT)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    workflow = models.ForeignKey("workflows.WorkflowInstance", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("story", "product", "workflow"),
                                    name="demand_drive_context_unique"),
        ]


class DriveAttempt(ImmutableModel):
    """Immutable prepared handoff, scoped to the current owner and revisions."""

    drive = models.ForeignKey(Drive, on_delete=models.PROTECT, related_name="attempts")
    sequence = models.PositiveIntegerField()
    command_id = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    story_revision = models.ForeignKey(StrategicRevision, on_delete=models.PROTECT)
    product_revision = models.ForeignKey(ProductRevision, on_delete=models.PROTECT)
    document = models.JSONField()
    digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("drive", "sequence"), name="demand_drive_attempt_sequence"),
        ]


class DriveCheckpoint(ImmutableModel):
    """Model report and scoped evidence references, never a quality verdict."""

    attempt = models.OneToOneField(DriveAttempt, on_delete=models.PROTECT, related_name="checkpoint")
    command_id = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    report = models.JSONField()
    digest = models.CharField(max_length=64)
    state = models.CharField(max_length=32)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class DriveAbandonment(ImmutableModel):
    """Owner closes an unresolved handoff, not a claim of stopped execution."""

    attempt = models.OneToOneField(DriveAttempt, on_delete=models.PROTECT, related_name="abandonment")
    command_id = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    reason = models.CharField(max_length=240)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class RepositoryRetirement(models.Model):
    """Durable intent before an external effect; uncertainty is never retried blindly."""
    command_id = models.UUIDField(unique=True)
    repository = models.OneToOneField(Repository, on_delete=models.PROTECT)
    plan = models.JSONField()
    digest = models.CharField(max_length=64)
    state = models.CharField(max_length=16, default="uncertain")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    receipt = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)


class RepositoryWorkCache(models.Model):
    """Current coverage and open pull identities, not historical decision evidence."""
    repository = models.OneToOneField(Repository, on_delete=models.PROTECT)
    captured_at = models.DateTimeField(null=True, blank=True)
    membership_digest = models.CharField(max_length=64, default="")
    pulls = models.JSONField(default=list)
    selected_issues = models.JSONField(default=list)
    selected_pulls = models.JSONField(default=list)
    refresh_id = models.UUIDField(null=True, blank=True)
    request_key = models.CharField(max_length=100, default="")
    requested_at = models.DateTimeField(null=True, blank=True)
    owner_epoch = models.PositiveBigIntegerField(null=True, blank=True)

    @property
    def open_pulls(self):
        return [row for row in self.pulls if row["state"] == "open"]


class GitHubWebhookEnrollment(models.Model):
    """Explicit owner-epoch opt-in to notification-driven projection repair."""
    repository = models.OneToOneField(Repository, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    active = models.BooleanField(default=True)
    repaired_at = models.DateTimeField(null=True, blank=True)
    attempted_at = models.DateTimeField(null=True, blank=True)


class GitHubRefreshHint(models.Model):
    """Compact delivery receipt; never stores the signed payload."""
    enrollment = models.ForeignKey(GitHubWebhookEnrollment, on_delete=models.PROTECT)
    delivery_id = models.UUIDField(unique=True)
    kind = models.CharField(max_length=16)
    external_id = models.PositiveBigIntegerField()
    number = models.PositiveBigIntegerField()
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    reconciled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=("enrollment", "processed_at", "id"),
                                name="github_hint_pending")]

class GitHubWebhookLifecycle(models.Model):
    """Owner-bound lifecycle receipt containing only sanitized metadata."""
    repository = models.ForeignKey(Repository, on_delete=models.PROTECT)
    repository_name = models.CharField(max_length=200)
    external_id = models.PositiveBigIntegerField()
    owner_epoch = models.PositiveBigIntegerField()
    command_id = models.UUIDField(unique=True)
    action = models.CharField(max_length=8)
    state = models.CharField(max_length=16, default="pending")
    code = models.CharField(max_length=48, default="pending")
    hook_id = models.PositiveBigIntegerField(null=True, blank=True)
    requested_at = models.DateTimeField(auto_now_add=True)
    observed_at = models.DateTimeField(null=True, blank=True)
    verified_delivery = models.UUIDField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("repository", "owner_epoch"), condition=models.Q(state="pending"),
            name="github_webhook_one_pending")]


class ReleaseTrain(ImmutableModel):
    """Owner-declared, frozen multi-repository delivery manifest."""

    key = models.SlugField(max_length=80, unique=True)
    command_id = models.UUIDField(unique=True)
    manifest = models.JSONField()
    digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class ReleaseTrainInspection(ImmutableModel):
    """Historical assessment, never authorization to merge or deploy."""

    train = models.ForeignKey(ReleaseTrain, on_delete=models.PROTECT, related_name="inspections")
    document = models.JSONField()
    digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("train", "owner_epoch", "digest"),
                                               name="demand_release_train_inspection")]


class ReleaseTrainDriveBinding(ImmutableModel):
    """Exact story link-set attachment, not permission to release."""

    story_revision = models.ForeignKey(StrategicRevision, on_delete=models.PROTECT)
    link_set = models.OneToOneField(StrategicLinkSet, on_delete=models.PROTECT)
    train = models.ForeignKey(ReleaseTrain, on_delete=models.PROTECT)
    command_id = models.UUIDField(unique=True)
    digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class ReleaseTrainCheckpointEvidence(ImmutableModel):
    """Scoped inspection reference accompanying an unchanged Drive v1 report."""

    checkpoint = models.OneToOneField(DriveCheckpoint, on_delete=models.PROTECT)
    binding = models.ForeignKey(ReleaseTrainDriveBinding, on_delete=models.PROTECT)
    inspection = models.ForeignKey(ReleaseTrainInspection, on_delete=models.PROTECT)
    digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class ReleaseTrainEffect(ImmutableModel):
    """External-effect correlation, not dispatch or permission to retry."""

    binding = models.ForeignKey(ReleaseTrainDriveBinding, on_delete=models.PROTECT)
    component = models.CharField(max_length=80)
    phase = models.CharField(max_length=16)
    target = models.CharField(max_length=64, blank=True)
    request_id = models.CharField(max_length=32, blank=True)
    revision = models.CharField(max_length=40)
    command_id = models.UUIDField(unique=True)
    digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("binding", "component", "phase", "target", "request_id"),
                                    name="demand_train_effect_slot"),
            models.UniqueConstraint(fields=("target", "request_id"), condition=~models.Q(request_id=""),
                                    name="demand_train_effect_request"),
        ]


class RepositoryRuntime(ImmutableModel):
    """Fresh owner-local active-release observation, separate from terminal receipts."""

    repository = models.ForeignKey(Repository, on_delete=models.PROTECT)
    target = models.CharField(max_length=64)
    observed_at = models.DateTimeField()
    document = models.JSONField()
    digest = models.CharField(max_length=64, unique=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()

    class Meta:
        indexes = [models.Index(fields=("repository", "target", "-observed_at"),
                                name="demand_repo_runtime_stream")]


class MausoleumEpitaph(ImmutableModel):
    """Curated retired decision, private to its owner epoch."""
    key = models.SlugField(max_length=80)
    number = models.PositiveIntegerField()
    document = models.JSONField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("owner_epoch", "key", "number"),
                                                name="demand_mausoleum_epitaph_revision")]


class MausoleumProposal(ImmutableModel):
    """Explicit decision labels for one current story revision; not inferred prose."""
    story = models.ForeignKey(StrategicRevision, on_delete=models.PROTECT)
    number = models.PositiveIntegerField()
    labels = models.JSONField()
    context = models.CharField(max_length=1000, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("owner_epoch", "story", "number"),
                                                name="demand_mausoleum_proposal_revision")]


class MausoleumDisposition(ImmutableModel):
    """Advisory disposition bound to exact relevant context and epitaph content."""
    story = models.ForeignKey(StrategicItem, on_delete=models.PROTECT)
    token = models.CharField(max_length=64)
    disposition = models.CharField(max_length=16)
    reason = models.CharField(max_length=500, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("owner_epoch", "story", "token"),
                                    name="demand_mausoleum_disposition_identity"),
            models.CheckConstraint(condition=models.Q(disposition__in=("dismissed", "revisit")),
                                   name="demand_mausoleum_disposition_kind"),
        ]
