"""Private narrative provenance. Zero is the existing historical corpus."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from apps.configuration.models import ImmutableModel


class _NarratorRecord(ImmutableModel):
    """Append-only inserts with cross-table validation, even outside forms."""

    class Meta:
        abstract = True
        default_permissions = ()

    def save(self, *args, **kwargs):
        if self._state.adding:
            self.full_clean()
        return super().save(*args, **kwargs)


class Drift(_NarratorRecord):
    """A numbered divergence under the same custody boundary as campaigns."""

    class Precision(models.TextChoices):
        YEAR = "year"
        MONTH = "month"
        DAY = "day"

    number = models.PositiveIntegerField(unique=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    epoch = models.PositiveBigIntegerField()
    name = models.CharField(max_length=160)
    operator_description = models.TextField()
    root_event = models.TextField()
    root_date = models.DateField(null=True, blank=True)
    precision = models.CharField(max_length=5, choices=Precision, null=True, blank=True)
    premise = models.TextField()
    consequences = models.TextField(blank=True)

    class Meta(_NarratorRecord.Meta):
        constraints = [
            models.CheckConstraint(condition=Q(number__range=(1, 98472)), name="annual_drift_range"),
            models.CheckConstraint(condition=Q(epoch__gte=1), name="annual_drift_epoch"),
            models.CheckConstraint(
                condition=(
                    Q(root_date__isnull=True, precision__isnull=True)
                    | (Q(root_date__isnull=False, precision__isnull=False) & (
                        Q(precision="day")
                        | Q(precision="month", root_date__day=1)
                        | Q(precision="year", root_date__month=1, root_date__day=1)
                    ))
                ),
                name="annual_drift_date_precision",
            ),
        ]


class DriftCampaign(_NarratorRecord):
    """Optional binding. Many campaigns may share one setting, never their articles."""

    drift = models.ForeignKey(Drift, on_delete=models.PROTECT, related_name="+")
    campaign = models.OneToOneField("annual.Campaign", on_delete=models.PROTECT, related_name="+")

    def clean(self):
        from .models import Campaign

        custody = Drift.objects.filter(pk=self.drift_id).values("owner_id", "epoch").first()
        if not custody or not Campaign.objects.filter(pk=self.campaign_id, **custody).exists():
            raise ValidationError("Campaign and drift require the same owner and epoch.")


def _published_history():
    from .models import Revision

    return Revision.objects.filter(
        article__campaign=None, article__original=None, review__isnull=False,
        number__gte=1, number__lte=F("article__published"),
    )


class DriftHistoricalReference(_NarratorRecord):
    """An editorial reason for citing history, optionally pinned to an approved version."""

    drift = models.ForeignKey(Drift, on_delete=models.PROTECT, related_name="+")
    article = models.ForeignKey("annual.Article", on_delete=models.PROTECT, related_name="+")
    revision = models.ForeignKey(
        "annual.Revision", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    reason = models.TextField()

    class Meta(_NarratorRecord.Meta):
        constraints = [
            models.UniqueConstraint(fields=("drift", "article"), name="annual_drift_reference"),
        ]

    def clean(self):
        candidates = _published_history().filter(article_id=self.article_id)
        if self.revision_id is None:
            candidates = candidates.filter(number=F("article__published"))
        else:
            candidates = candidates.filter(pk=self.revision_id)
        if not candidates.exists():
            raise ValidationError("Expected a reviewed historical revision of this article.")


class DriftDerivedEvent(_NarratorRecord):
    """Describe causality without approving or changing the campaign article."""

    class Role(models.TextChoices):
        PRECURSOR = "precursor"
        TRIGGER = "trigger"
        CONSEQUENCE = "consequence"

    drift = models.ForeignKey(Drift, on_delete=models.PROTECT, related_name="+")
    article = models.OneToOneField("annual.Article", on_delete=models.PROTECT, related_name="+")
    role = models.CharField(max_length=11, choices=Role)

    class Meta(_NarratorRecord.Meta):
        constraints = [
            models.CheckConstraint(
                condition=Q(role__in=("precursor", "trigger", "consequence")),
                name="annual_drift_role",
            ),
        ]

    def clean(self):
        from .models import Article

        campaigns = DriftCampaign.objects.filter(drift_id=self.drift_id).values("campaign_id")
        if not Article.objects.filter(
            pk=self.article_id, campaign_id__in=campaigns, seed=None,
        ).filter(
            Q(original=None) | Q(original_id__in=_published_history().values("pk"),
                                 original__article__edition_id=F("edition_id"))
        ).exists():
            raise ValidationError("Expected fiction or a same-day historical variant in this drift.")
