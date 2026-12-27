"""The public record and private variants have distinct, fixed identities."""
from datetime import date

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.configuration.models import ImmutableModel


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


class Revision(ImmutableModel):
    article = models.ForeignKey(Article, on_delete=models.PROTECT)
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=180)
    body = models.TextField()
    place = models.ForeignKey(Place, on_delete=models.PROTECT)
    category = models.ForeignKey(Category, on_delete=models.PROTECT)
    provenance = models.CharField(max_length=400)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["article", "number"],
                                               name="annual_revision")]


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


class PressIdentity(ImmutableModel):
    """A curated identity, distinct even when two people share a name."""

    name = models.CharField(max_length=140)
    agency = models.BooleanField(default=False)
    wikipedia = models.URLField(max_length=450, blank=True)


class PressRecord(ImmutableModel):
    """Publication evidence pinned to a single historical revision."""

    revision = models.OneToOneField(Revision, on_delete=models.PROTECT)
    issued = models.DateField()
    outlet = models.CharField(max_length=160)
    country = models.CharField(max_length=80)
    headline = models.CharField(max_length=260, blank=True)
    locator = models.CharField(max_length=120)
    genre = models.CharField(
        max_length=16,
        choices=[
            ("report", "Noticia"),
            ("opinion", "Opinión"),
            ("forecast", "Previsión"),
            ("record", "Acta"),
            ("profile", "Semblanza reconstruida"),
            ("document", "Documento de época"),
        ],
    )
    evidence = models.CharField(max_length=160)
    event_start = models.DateField(null=True, blank=True)
    event_end = models.DateField(null=True, blank=True)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=Q(issued__range=(date(1967, 1, 1), date(1967, 12, 31)))
                & (
                    Q(event_end__isnull=True)
                    | (
                        Q(event_start__isnull=False)
                        & Q(event_end__gte=models.F("event_start"))
                    )
                )
                & ~Q(evidence="")
                & ~Q(outlet=""),
                name="annual_press_dates",
            ),
        )


class PressCredit(ImmutableModel):
    record = models.ForeignKey(PressRecord, on_delete=models.PROTECT)
    identity = models.ForeignKey(PressIdentity, on_delete=models.PROTECT)
    printed = models.CharField(max_length=160)
    role = models.CharField(
        max_length=12, choices=[("signature", "Firma"), ("mention", "Mención")]
    )
    position = models.PositiveIntegerField()

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["record", "role", "position"], name="annual_credit_order"
            ),
        )


class NotableBirth(models.Model):
    identity = models.OneToOneField(PressIdentity, on_delete=models.PROTECT)
    born = models.DateField()
    summary = models.CharField(max_length=220)
    source = models.URLField(max_length=600)
    confirmed = models.BooleanField(default=False)
    approved = models.BooleanField(default=False)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=Q(born__lt=date(1967, 1, 1)) & ~Q(source="") & ~Q(summary=""),
                name="annual_past_birth",
            ),
        )
