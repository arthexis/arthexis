"""Relational configuration, immutable revisions, and typed record storage."""

from django.conf import settings
from django.db import models

from .codec import ConfigurationError


class ImmutableQuerySet(models.QuerySet):
    def bulk_create(self, objs, *args, **kwargs):
        # Publication is a service-controlled insert, not a bulk upsert.
        raise ConfigurationError("Published configuration requires individual inserts.")

    def update(self, **kwargs):
        raise ConfigurationError("Published configuration is immutable.")

    def delete(self):
        raise ConfigurationError("Published configuration is immutable.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise ConfigurationError("Published configuration is immutable.")


class ImmutableModel(models.Model):
    objects = ImmutableQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding or self.pk is not None:
            raise ConfigurationError("Published configuration is immutable.")
        kwargs["force_insert"] = True
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ConfigurationError("Published configuration is immutable.")


class Definition(models.Model):
    key = models.SlugField(max_length=80, unique=True)
    draft = models.JSONField()
    version = models.PositiveIntegerField(default=1)
    latest_revision = models.PositiveIntegerField(default=0)
    reviewed_digest = models.CharField(max_length=64, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="+",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        permissions = [
            ("review_definition", "Can review configuration definition"),
            ("publish_definition", "Can publish configuration definition"),
        ]


class Revision(ImmutableModel):
    definition = models.ForeignKey(
        Definition, on_delete=models.PROTECT, related_name="revisions"
    )
    number = models.PositiveIntegerField()
    document = models.JSONField()
    digest = models.CharField(max_length=64)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    published_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("definition", "number"), name="configuration_revision_unique"
            )
        ]


class RevisionDependency(ImmutableModel):
    revision = models.ForeignKey(
        Revision, on_delete=models.PROTECT, related_name="dependencies"
    )
    field_id = models.SlugField(max_length=80)
    target = models.ForeignKey(
        Revision, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("revision", "field_id"), name="configuration_dependency_unique"
            )
        ]


class Record(models.Model):
    definition = models.ForeignKey(Definition, on_delete=models.PROTECT)
    revision = models.ForeignKey(Revision, on_delete=models.PROTECT)
    native_node = models.ForeignKey(
        "nodes.Node", null=True, blank=True, on_delete=models.PROTECT
    )
    version = models.PositiveIntegerField(default=1)
    values = models.JSONField(default=dict)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("definition", "native_node"),
                name="configuration_native_extension_unique",
            )
        ]


class RecordLink(models.Model):
    record = models.ForeignKey(Record, on_delete=models.CASCADE, related_name="links")
    field_id = models.SlugField(max_length=80)
    target = models.ForeignKey(Record, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("record", "field_id"), name="configuration_record_link_unique"
            )
        ]
