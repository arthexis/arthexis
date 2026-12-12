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


class MailProvider(models.Model):
    """Owner-selected provider; endpoint and TLS identity are host configuration."""

    name = models.SlugField(unique=True)
    kind = models.CharField(max_length=16, choices=[("gway", "GWay Mail"), ("smtp", "SMTP")])
    sender = models.EmailField()
    profile = models.SlugField(default="default")
    enabled = models.BooleanField(default=False)
    priority = models.PositiveIntegerField(default=100)


class MailMessage(models.Model):
    """Ordinary outbound mail only; recovery messages are never queued here."""

    import uuid

    request_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    provider = models.ForeignKey(MailProvider, on_delete=models.PROTECT)
    recipient = models.EmailField()
    subject = models.CharField(max_length=200)
    body = models.TextField()
    expires_at = models.DateTimeField()
    state = models.CharField(max_length=16, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)


class MailDelivery(models.Model):
    """Content-free delivery evidence, including ephemeral recovery attempts."""

    import uuid

    request_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    provider = models.ForeignKey(MailProvider, on_delete=models.PROTECT)
    message = models.ForeignKey(MailMessage, null=True, blank=True, on_delete=models.PROTECT)
    purpose = models.CharField(max_length=32)
    state = models.CharField(max_length=16, default="attempting")
    updated_at = models.DateTimeField(auto_now=True)


class RecoveryMailRequest(models.Model):
    """Expiring local intent; never stores a reset URL or token."""

    user = models.ForeignKey("auth.User", on_delete=models.PROTECT)
    provider = models.ForeignKey(MailProvider, on_delete=models.PROTECT)
    email = models.EmailField()
    state = models.CharField(max_length=16, default="pending")
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user"], condition=models.Q(state="pending"),
                                    name="one_pending_recovery_per_user"),
        ]
