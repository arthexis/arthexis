"""The public record and private variants have distinct, fixed identities."""
from datetime import date
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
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


class Timeline(ImmutableModel):
    """Shared setting within an owner epoch. Zero belongs only to history."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    epoch = models.PositiveBigIntegerField()
    drift_id = models.PositiveIntegerField()
    setting = models.TextField(blank=True, max_length=6000)

    class Meta:
        constraints = (
            models.UniqueConstraint(fields=["owner", "epoch", "drift_id"], name="annual_line_scope"),
            models.CheckConstraint(condition=Q(drift_id__range=(1, 98472)), name="annual_line_range"),
        )


class Campaign(ImmutableModel):
    identity = models.UUIDField(default=uuid4, unique=True, editable=False)
    timeline = models.ForeignKey(Timeline, null=True, blank=True, on_delete=models.PROTECT)

    def clean(self):
        """Reject links outside this campaign's owner and epoch."""
        super().clean()
        if self.timeline_id and not Timeline.objects.filter(
            pk=self.timeline_id, owner_id=self.owner_id, epoch=self.epoch
        ).exists():
            raise ValidationError("Timeline outside campaign scope.")

    def save(self, *args, **kwargs):
        """Validate the optional setting before inserting an immutable campaign."""
        self.clean()
        return super().save(*args, **kwargs)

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


class PeriodProduct(models.Model):
    """A documented product in one market, independent of play and reader identity."""

    key = models.SlugField(unique=True)
    maker = models.CharField(max_length=120)
    product = models.CharField(max_length=140)
    market = models.CharField(max_length=100)
    first = models.DateField()
    last = models.DateField()
    evidence = models.CharField(max_length=300)
    source = models.URLField(max_length=600)
    corroboration = models.URLField(max_length=600, blank=True)
    copy = models.CharField(max_length=300)
    rights = models.CharField(max_length=200)
    authentic = models.BooleanField(default=False)
    permission = models.URLField(max_length=600, blank=True)
    approved = models.BooleanField(default=False)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=Q(
                    first__gte=date(1967, 1, 1),
                    last__lte=date(1967, 12, 31),
                    last__gte=models.F("first"),
                )
                & ~Q(source="")
                & ~Q(rights="")
                & ~Q(evidence=""),
                name="annual_product_window",
            ),
            models.CheckConstraint(
                condition=Q(authentic=False)
                | (Q(first=models.F("last")) & ~Q(permission="")),
                name="annual_ad_reproduction",
            ),
        )


class ColumnPlacement(ImmutableModel):
    """An editorial placement on the existing article, never a submission channel."""

    article = models.OneToOneField(Article, on_delete=models.PROTECT)
    column = models.CharField(
        max_length=10,
        choices=[("local", "Noticias locales"), ("notice", "Avisos personales")],
    )
    through = models.DateField(null=True, blank=True)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=Q(column__in=["notice", "local"])
                & (
                    Q(through__isnull=True)
                    | Q(through__range=(date(1967, 1, 1), date(1967, 12, 31)))
                ),
                name="annual_column_bound",
            ),
        )

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.article.original_id or (
            self.through and self.through < self.article.edition_id
        ):
            raise ValidationError(
                "Use the original placement and a valid inclusive end."
            )
