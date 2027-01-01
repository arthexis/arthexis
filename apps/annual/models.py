"""The public record and private variants have distinct, fixed identities."""
from datetime import date
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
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


class Bitacora(models.Model):
    """Curated retrospective timeline, independent from the dated newspaper."""

    slug = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=180)
    summary = models.TextField()
    published = models.BooleanField(default=False)

    class Meta:
        ordering = ("name", "slug")
        verbose_name = "Bitácora"
        verbose_name_plural = "Bitácoras"

    def __str__(self):
        return self.name


class BitacoraEntry(models.Model):
    DAY, MONTH, YEAR, RANGE = "day", "month", "year", "range"
    PRECISIONS = [(DAY, "Día"), (MONTH, "Mes"), (YEAR, "Año"), (RANGE, "Intervalo")]
    bitacora = models.ForeignKey(Bitacora, on_delete=models.PROTECT, related_name="entries")
    slug = models.SlugField(max_length=100)
    start = models.DateField()
    end = models.DateField()
    precision = models.CharField(max_length=5, choices=PRECISIONS)
    title = models.CharField(max_length=180)
    summary = models.TextField()
    place = models.CharField(max_length=160, blank=True, default="")
    source = models.ForeignKey(Source, on_delete=models.PROTECT)
    evidence = models.CharField(max_length=400)
    published = models.BooleanField(default=False)
    context = models.BooleanField(default=False, help_text="A related event, not a direct action by the person.")

    class Meta:
        ordering = ("start", "end", "slug")
        verbose_name = "Entrada de bitácora"
        verbose_name_plural = "Entradas de bitácora"
        constraints = [
            models.UniqueConstraint(fields=("bitacora", "slug"), name="annual_bitacora_slug"),
            models.CheckConstraint(
                condition=Q(precision__in=("day", "month", "year", "range")) & Q(end__gte=models.F("start")) &
                (Q(precision="day", end=models.F("start")) | (~Q(precision="day") & Q(end__gt=models.F("start")))),
                name="annual_bitacora_interval",
            ),
        ]

    def clean(self):
        from calendar import monthrange
        from urllib.parse import urlsplit

        from django.core.exceptions import ValidationError

        errors = {}
        if self.start and self.end:
            if self.end < self.start:
                errors["end"] = "El intervalo no puede terminar antes de comenzar."
            elif self.precision == self.DAY and self.start != self.end:
                errors["end"] = "Un día exacto debe tener los mismos extremos."
            elif self.precision == self.MONTH and (
                self.start.day != 1 or self.end != date(
                    self.start.year, self.start.month, monthrange(self.start.year, self.start.month)[1])
            ):
                errors["end"] = "Usa el primer y último día del mes como límites."
            elif self.precision == self.YEAR and (
                self.start != date(self.start.year, 1, 1) or self.end != date(self.start.year, 12, 31)
            ):
                errors["end"] = "Usa los límites completos del año."
            elif self.precision == self.RANGE and self.start >= self.end:
                errors["end"] = "Un intervalo requiere dos días distintos."
        url = Source.objects.filter(pk=self.source_id).values_list("url", flat=True).first() if self.source_id else None
        if url:
            try:
                parsed = urlsplit(url)
                if (parsed.scheme != "https" or not parsed.hostname or
                        parsed.username is not None or parsed.password is not None):
                    raise ValueError
            except ValueError:
                errors["source"] = "La referencia debe ser HTTPS, sin credenciales."
        if not (self.summary or "").strip() or not (self.evidence or "").strip():
            errors["evidence"] = "Incluye un resumen y el fundamento documental."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    @property
    def date_label(self):
        if self.precision == self.DAY:
            return self.start.strftime("%d/%m/%Y")
        if self.precision == self.MONTH:
            months = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                      "septiembre", "octubre", "noviembre", "diciembre")
            return f"{months[self.start.month-1]} de {self.start.year}"
        if self.precision == self.YEAR:
            return str(self.start.year)
        # Whole-year bounds are displayed as years, not fabricated exact dates.
        if (self.start.month, self.start.day, self.end.month, self.end.day) == (1, 1, 12, 31):
            return f"{self.start.year}–{self.end.year}"
        return f"{self.start:%d/%m/%Y} – {self.end:%d/%m/%Y}"

    @property
    def machine_date(self):
        if self.precision == self.DAY:
            return self.start.isoformat()
        if self.precision == self.MONTH:
            return self.start.strftime("%Y-%m")
        if self.precision == self.YEAR:
            return str(self.start.year)
        return ""

    @property
    def era(self):
        if self.end < date(1967, 1, 1):
            return "Antes de 1967"
        if self.start > date(1967, 12, 31):
            return "Después de 1967"
        if self.start.year == self.end.year == 1967:
            return "1967"
        return "Abarca 1967"

    def __str__(self):
        return self.title


class BitacoraArticle(models.Model):
    """A reviewed revision supports a relationship to a stable historical article."""

    entry = models.ForeignKey(BitacoraEntry, on_delete=models.PROTECT, related_name="article_links")
    revision = models.ForeignKey(Revision, on_delete=models.PROTECT, related_name="bitacora_links")

    class Meta:
        verbose_name = "Artículo en bitácora"
        verbose_name_plural = "Artículos en bitácora"
        constraints = [models.UniqueConstraint(fields=("entry", "revision"), name="annual_bitacora_revision")]

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.revision_id and not Revision.objects.filter(
            pk=self.revision_id, article__campaign__isnull=True, article__original__isnull=True,
            review__isnull=False,
        ).exists():
            raise ValidationError({"revision": "Relaciona únicamente una revisión histórica revisada."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class BitacoraEditReceipt(ImmutableModel):
    """Immutable, local evidence of an explicit editorial decision."""

    command_id = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    bitacora_slug = models.SlugField(max_length=80)
    entry_slug = models.SlugField(max_length=100, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    epoch = models.PositiveBigIntegerField()
    binding = models.ForeignKey("governance.OperatorBinding", null=True, on_delete=models.PROTECT)
    review = models.CharField(max_length=400)
    before = models.JSONField(null=True)
    after = models.JSONField()
    result_digest = models.CharField(max_length=64)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        default_permissions = ()
        indexes = [models.Index(fields=("bitacora_slug", "entry_slug", "-id"),
                                name="annual_bitacora_edit_target")]


class TerminalDossier(models.Model):
    """Fictional, authenticated-only assessment, not historical evidence."""

    bitacora = models.OneToOneField(Bitacora, on_delete=models.PROTECT, related_name="terminal_dossier")
    restriction = models.CharField(max_length=2000)
    published = models.BooleanField(default=False, help_text="Visible only to authenticated active readers.")

    class Meta:
        default_permissions = ()
        verbose_name = "Expediente de Terminal"
        verbose_name_plural = "Expedientes de Terminal"

    def __str__(self):
        return str(self.bitacora)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class TerminalAbility(models.Model):
    """One observed ability, classified by the Institution after observation."""

    CLASSIFICATIONS = (
        ("anima", "Aṇimā"), ("mahima", "Mahimā"), ("garima", "Garimā"),
        ("laghima", "Laghimā"), ("prapti", "Prāpti"), ("prakamya", "Prākāmya"),
        ("ishitva", "Īśitva"), ("vashitva", "Vaśitva"),
    )
    dossier = models.ForeignKey(TerminalDossier, on_delete=models.PROTECT, related_name="abilities")
    name = models.CharField(max_length=180)
    description = models.CharField(max_length=2000)
    siddhi = models.CharField(max_length=12, choices=CLASSIFICATIONS)
    level = models.PositiveSmallIntegerField(choices=[(n, str(n)) for n in range(1, 6)])

    class Meta:
        default_permissions = ()
        ordering = ("siddhi", "level", "name")
        verbose_name = "Habilidad observada"
        verbose_name_plural = "Habilidades observadas"
        constraints = [
            models.UniqueConstraint(fields=("dossier", "siddhi", "level"), name="annual_terminal_ability_level"),
            models.UniqueConstraint(fields=("dossier", "name"), name="annual_terminal_ability_name"),
            models.CheckConstraint(condition=Q(level__gte=1, level__lte=5), name="annual_terminal_level_bounds"),
            models.CheckConstraint(condition=Q(siddhi__in=("anima", "mahima", "garima", "laghima", "prapti",
                                                           "prakamya", "ishitva", "vashitva")),
                                   name="annual_terminal_siddhi_class"),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class SubscriberBitacora(models.Model):
    """Reader-authored material is separate from the editorial historical record."""


    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    slug = models.UUIDField(default=uuid4, unique=True, editable=False)
    name = models.CharField(max_length=180)
    summary = models.TextField(max_length=6000)

    class Meta:
        ordering = ("name", "slug")
        default_permissions = ()


class SubscriberEntry(models.Model):
    bitacora = models.ForeignKey(SubscriberBitacora, on_delete=models.CASCADE, related_name="entries")
    start = models.DateField()
    end = models.DateField()
    precision = models.CharField(max_length=5, choices=BitacoraEntry.PRECISIONS)
    title = models.CharField(max_length=180)
    summary = models.TextField(max_length=6000)
    place = models.CharField(max_length=160, blank=True)
    source_url = models.URLField(max_length=1000, blank=True)
    evidence = models.CharField(max_length=400, blank=True)
    context = models.BooleanField(default=False)
    revisions = models.ManyToManyField(Revision, blank=True, related_name="+")

    class Meta:
        ordering = ("start", "end", "pk")
        default_permissions = ()
        constraints = [models.CheckConstraint(
            condition=Q(precision__in=("day", "month", "year", "range")) & Q(end__gte=models.F("start")) &
                (Q(precision="day", end=models.F("start")) | (~Q(precision="day") & Q(end__gt=models.F("start")))),
            name="annual_subscriber_interval")]

    DAY, MONTH, YEAR, RANGE = BitacoraEntry.DAY, BitacoraEntry.MONTH, BitacoraEntry.YEAR, BitacoraEntry.RANGE
    date_label = BitacoraEntry.date_label
    machine_date = BitacoraEntry.machine_date
    era = BitacoraEntry.era

    def clean(self):
        from calendar import monthrange
        from urllib.parse import urlsplit
        from django.core.exceptions import ValidationError

        if self.start and self.end:
            if self.end < self.start or (self.precision == self.DAY and self.end != self.start):
                raise ValidationError({"end": "Comprueba los límites del intervalo."})
            if self.precision == self.MONTH and (self.start.day != 1 or self.end != date(
                    self.start.year, self.start.month, monthrange(self.start.year, self.start.month)[1])):
                raise ValidationError({"end": "Usa los límites completos del mes."})
            if self.precision == self.YEAR and (self.start != date(self.start.year, 1, 1)
                                                or self.end != date(self.start.year, 12, 31)):
                raise ValidationError({"end": "Usa los límites completos del año."})
            if self.precision == self.RANGE and self.start >= self.end:
                raise ValidationError({"end": "Un intervalo requiere dos días distintos."})
        if self.source_url:
            try:
                url = urlsplit(self.source_url)
                if url.scheme != "https" or not url.hostname or url.username is not None or url.password is not None:
                    raise ValueError
            except ValueError:
                raise ValidationError({"source_url": "La referencia debe ser HTTPS sin credenciales."})
