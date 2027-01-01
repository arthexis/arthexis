"""The public record and private variants have distinct, fixed identities."""
from datetime import date

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.configuration.models import ImmutableModel

from .drift import (
    Drift as Drift,
    DriftCampaign as DriftCampaign,
    DriftDerivedEvent as DriftDerivedEvent,
    DriftHistoricalReference as DriftHistoricalReference,
)


class Edition(models.Model):
    day = models.DateField(primary_key=True)

    class Meta:
        constraints = [models.CheckConstraint(
            condition=Q(day__range=(date(1967, 1, 1), date(1967, 12, 31))),
            name="annual_year")]


class Place(ImmutableModel):
    name = models.CharField(max_length=160, unique=True)


class Category(ImmutableModel):
    name = models.CharField(max_length=100, unique=True)


class Source(ImmutableModel):
    url = models.URLField(max_length=1000, unique=True)


class Campaign(ImmutableModel):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    epoch = models.PositiveBigIntegerField()
    name = models.CharField(max_length=100)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["owner", "epoch", "name"], name="annual_campaign")]


class Article(models.Model):
    edition = models.ForeignKey(Edition, on_delete=models.PROTECT)
    seed = models.CharField(max_length=40, unique=True, null=True)
    campaign = models.ForeignKey(Campaign, null=True, on_delete=models.PROTECT)
    original = models.ForeignKey("Revision", null=True, on_delete=models.PROTECT,
                                 related_name="variants")
    version = models.PositiveIntegerField(default=0)
    published = models.PositiveIntegerField(default=0)

    @property
    def kind(self):
        """Classify by immutable provenance, never by punctuation or user input."""
        if self.campaign_id is None:
            return "historical"
        return "alternative" if self.original_id is not None else "fiction"

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(campaign__isnull=False) |
                                   Q(original__isnull=True), name="annual_variant_private"),
            models.CheckConstraint(condition=Q(published__lte=models.F("version")),
                                   name="annual_version_order"),
            models.UniqueConstraint(fields=["campaign", "original"], name="annual_override")
        ]


POLARITIES = (("daga", "Daga ♠"), ("copa", "Copa ♥"), ("hilo", "Hilo ♣"), ("velo", "Velo ♦"))
POLARITY_CODES = ("", *dict(POLARITIES))


class Revision(ImmutableModel):
    article = models.ForeignKey(Article, on_delete=models.PROTECT)
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=180)
    body = models.TextField()
    polarity = models.CharField(max_length=4, choices=POLARITIES, blank=True, default="", db_default="")
    place = models.ForeignKey(Place, on_delete=models.PROTECT)
    category = models.ForeignKey(Category, on_delete=models.PROTECT)
    provenance = models.CharField(max_length=400)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["article", "number"], name="annual_revision"),
            models.CheckConstraint(condition=Q(polarity__in=POLARITY_CODES), name="annual_polarity"),
        ]


class Citation(ImmutableModel):
    revision = models.ForeignKey(Revision, on_delete=models.PROTECT)
    source = models.ForeignKey(Source, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["revision", "source"],
                                               name="annual_citation")]


class Review(ImmutableModel):
    revision = models.OneToOneField(Revision, on_delete=models.PROTECT)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    note = models.CharField(max_length=400)
    created = models.DateTimeField(auto_now_add=True)


class Listing(models.Model):
    period = models.CharField(max_length=5)
    position = models.PositiveIntegerField()
    medium = models.CharField(max_length=80)
    title = models.CharField(max_length=240)
    venue = models.TextField()
    hour = models.CharField(max_length=80)
    place = models.ForeignKey(Place, on_delete=models.PROTECT)
    source = models.ForeignKey(Source, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["period", "position"],
                                              name="annual_listing")]


class NewsFocus(ImmutableModel):
    """Optional reviewed geography belonging to one edition of a story."""

    revision = models.OneToOneField(Revision, related_name="focus", on_delete=models.PROTECT)
    canonical = models.CharField(max_length=160)
    precision = models.CharField(max_length=8, choices=[
        ("city", "Ciudad"), ("region", "Región"), ("country", "País"),
    ])
    latitude = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    longitude = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    provenance = models.CharField(max_length=400)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~Q(canonical="") & ~Q(provenance="") & (
                    Q(precision="city", latitude__isnull=False, longitude__isnull=False,
                      latitude__range=(-90, 90), longitude__range=(-180, 180))
                    | Q(precision__in=("region", "country"), latitude=None, longitude=None)
                ),
                name="annual_focus_coordinates",
            ),
        ]


class EditorialReceipt(ImmutableModel):
    """One historical write in the same transaction as the signed revision."""

    command_id = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    operation = models.CharField(max_length=7, choices=[("draft", "Draft"), ("publish", "Publish")])
    revision = models.ForeignKey(Revision, on_delete=models.PROTECT)
    published = models.PositiveIntegerField()
    epoch = models.PositiveBigIntegerField()
    binding = models.ForeignKey("governance.OperatorBinding", on_delete=models.PROTECT)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        default_permissions = ()
        constraints = [models.UniqueConstraint(
            fields=["revision", "operation"], name="annual_single_effect")]
