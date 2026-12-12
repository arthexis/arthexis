from django.db import models


class SchemaGeneration(models.Model):
    """Records the database family that owns this data directory."""

    generation = models.PositiveSmallIntegerField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AdministratorSetup(models.Model):
    """Durable initial delivery intent; never stores a password or token."""

    user = models.OneToOneField(
        "auth.User", on_delete=models.PROTECT, related_name="administrator_setup",
    )
    email = models.EmailField()
    state = models.CharField(
        max_length=16,
        choices=[(value, value) for value in ("pending", "attempting", "sent", "uncertain", "obsolete")],
        default="pending",
    )
    updated_at = models.DateTimeField(auto_now=True)
