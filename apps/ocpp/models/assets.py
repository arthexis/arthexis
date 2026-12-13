"""Charger, connector, and station-model records."""


from django.db import models
from django.utils import timezone



class StationModel(models.Model):
    vendor = models.CharField(max_length=120)
    family = models.CharField(max_length=120, blank=True)
    model = models.CharField(max_length=120)
    preferred_protocol = models.CharField(max_length=20, default="ocpp1.6")
    integration_notes = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("vendor", "model"), name="unique_station_model"
            )
        ]

    def __str__(self) -> str:
        return f"{self.vendor} {self.model}"


class ChargerQuerySet(models.QuerySet):
    """Composable operational selections for charger fleet state."""

    def enabled(self):
        return self.filter(active=True)

    def disabled(self):
        return self.filter(active=False)

    def connected(self):
        return self.filter(connection__lease_expires_at__gte=timezone.now())

    def disconnected(self):
        return self.exclude(connection__lease_expires_at__gte=timezone.now())

    def charging(self):
        return self.connected().filter(
            transactions__recovery_state="active",
            transactions__stopped_at__isnull=True,
            transactions__historical=False,
        ).distinct()

    def unresolved(self):
        return self.filter(
            transactions__recovery_state="unresolved",
            transactions__stopped_at__isnull=True,
            transactions__historical=False,
        ).distinct()

    def historical(self):
        """Return chargers with retained historical transaction evidence."""
        return self.filter(transactions__historical=True).distinct()

    def idle(self):
        charging = self.charging().values("pk")
        unresolved = self.unresolved().values("pk")
        return self.connected().exclude(pk__in=charging).exclude(pk__in=unresolved)


class ChargerManager(models.Manager.from_queryset(ChargerQuerySet)):
    """Django-native manager for charger identity and fleet selections."""

    def get_by_natural_key(self, identity: str):
        return self.get(identity=identity)


class Charger(models.Model):
    class AuthorizationMode(models.TextChoices):
        OPEN = "open", "Open"
        RESTRICTED = "restricted", "Restricted"

    objects = ChargerManager()

    identity = models.CharField(max_length=120, unique=True)
    connection_token_hash = models.CharField(max_length=128, blank=True)
    enrolled_at = models.DateTimeField(null=True, blank=True)
    authority_cutover_at = models.DateTimeField(null=True, blank=True)
    protocol_mode = models.CharField(
        choices=AuthorizationMode.choices,
        default=AuthorizationMode.RESTRICTED,
        max_length=16,
    )
    authorization_mode = models.CharField(
        choices=AuthorizationMode.choices,
        default=AuthorizationMode.RESTRICTED,
        max_length=16,
    )
    station_model = models.ForeignKey(
        StationModel,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="chargers",
    )
    node = models.ForeignKey(
        "nodes.Node",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="chargers",
    )
    active = models.BooleanField(default=True)
    connected_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return self.identity

    def natural_key(self) -> tuple[str]:
        return (self.identity,)

class ChargerConnection(models.Model):
    """The currently connected consumer for one charger."""

    charger = models.OneToOneField(
        Charger,
        on_delete=models.CASCADE,
        related_name="connection",
    )
    channel_name = models.CharField(max_length=255)
    protocol = models.CharField(max_length=12)
    connected_at = models.DateTimeField(auto_now=True)
    last_seen_at = models.DateTimeField(default=timezone.now)
    heartbeat_interval_seconds = models.PositiveIntegerField(null=True, blank=True)
    lease_expires_at = models.DateTimeField(default=timezone.now, db_index=True)


class Connector(models.Model):
    charger = models.ForeignKey(
        Charger, on_delete=models.CASCADE, related_name="connectors"
    )
    number = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=30, default="available")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("charger", "number"), name="unique_charger_connector"
            )
        ]
