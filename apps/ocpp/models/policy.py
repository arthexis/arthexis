"""Instance-level OCPP admission policy."""

from django.db import models


class OcppPolicy(models.Model):
    """Persistent policy for accepting chargers into this Arthexis instance."""

    class AdmissionMode(models.TextChoices):
        OPEN = "open", "Open"
        RESTRICTED = "restricted", "Restricted"

    SINGLETON_PK = 1

    charger_admission_mode = models.CharField(
        choices=AdmissionMode.choices,
        default=AdmissionMode.OPEN,
        max_length=16,
    )
    protocol_mode = models.CharField(
        choices=AdmissionMode.choices,
        default=AdmissionMode.OPEN,
        max_length=16,
    )
    card_mode = models.CharField(
        choices=AdmissionMode.choices,
        default=AdmissionMode.OPEN,
        max_length=16,
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"charger admission: {self.charger_admission_mode}"
