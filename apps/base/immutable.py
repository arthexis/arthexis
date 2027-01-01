"""Immutable publication and audit records."""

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


