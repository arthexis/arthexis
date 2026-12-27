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


class AlmanacNote(models.Model):
    """Independent editorial context indexed on the Gregorian issue, never a campaign."""

    class Kind(models.TextChoices):
        FEAST = "feast", "Santoral"
        MEMORY = "memory", "En un día como hoy"

    issue = models.DateField()
    kind = models.CharField(max_length=12, choices=Kind.choices)
    year = models.PositiveSmallIntegerField()
    summary = models.CharField(max_length=400)
    source = models.URLField(max_length=600)
    passages = models.CharField(max_length=150, blank=True)
    approved = models.BooleanField(default=False)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["issue", "kind"], name="annual_almanac_one"
            ),
            models.CheckConstraint(
                condition=Q(issue__range=(date(1967, 1, 1), date(1967, 12, 31)))
                & (
                    Q(kind="memory", year__range=(1, 1966), passages="")
                    | Q(kind="feast", year=1967)
                )
                & ~Q(source="")
                & ~Q(summary=""),
                name="annual_almanac_date",
            ),
        )


class HistoricalDraw(models.Model):
    """A documented Mexican draw, never a ticket advertisement."""

    issue = models.DateField()
    series = models.CharField(max_length=100)
    number = models.CharField(max_length=40, blank=True)
    source = models.URLField(max_length=600)
    approved = models.BooleanField(default=False)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["issue", "series", "number"], name="annual_draw_key"
            ),
            models.CheckConstraint(
                condition=Q(issue__range=(date(1967, 1, 1), date(1967, 12, 31)))
                & ~Q(source="")
                & ~Q(series=""),
                name="annual_draw_date",
            ),
        )


class HistoricalPrize(models.Model):
    draw = models.ForeignKey(
        HistoricalDraw, related_name="prizes", on_delete=models.PROTECT
    )
    label = models.CharField(max_length=80)
    ticket = models.CharField(max_length=32)
    pesos = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    source = models.URLField(max_length=600)
    approved = models.BooleanField(default=False)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["draw", "label", "ticket"], name="annual_prize_key"
            ),
            models.CheckConstraint(
                condition=(Q(pesos__gt=0) | Q(pesos__isnull=True))
                & ~Q(ticket="")
                & ~Q(label="")
                & ~Q(source=""),
                name="annual_prize_evidence",
            ),
        )


class Film(models.Model):
    original = models.CharField(max_length=160, unique=True)
    note = models.CharField(max_length=300)


class FilmOpening(models.Model):
    film = models.ForeignKey(Film, on_delete=models.PROTECT)
    local_title = models.CharField(max_length=160, blank=True)
    territory = models.CharField(max_length=120)
    start = models.DateField()
    last_confirmed = models.DateField(null=True, blank=True)
    source = models.URLField(max_length=600)
    approved = models.BooleanField(default=False)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["film", "territory", "start"], name="annual_film_key"
            ),
            models.CheckConstraint(
                condition=Q(start__range=(date(1967, 1, 1), date(1967, 12, 31)))
                & (
                    Q(last_confirmed__isnull=True)
                    | Q(last_confirmed__gte=models.F("start"))
                )
                & ~Q(source="")
                & ~Q(territory=""),
                name="annual_film_date",
            ),
        )
