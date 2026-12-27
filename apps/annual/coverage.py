"""Live editorial coverage. Aggregate only. No saved counters or campaign identifiers."""

import json
from collections import Counter
from datetime import date, timedelta
from importlib.resources import files
from importlib.util import find_spec
from statistics import median

from django.core.exceptions import PermissionDenied
from django.db.models import F

from apps.governance.models import OwnerState

from . import models
from .editor import scope

START = date(1967, 1, 1)
FIELDS = [
    "articles",
    "unique_news",
    "profiles",
    "drafts",
    "active_events",
    "listings",
    "films",
    "stations",
    "notices",
    "local",
    "feasts",
    "anniversaries",
    "births",
    "games",
    "ads",
    "draws",
]


def _references():
    """Optional sources arrive in parallel review branches. Do not require their tables."""
    calendar = {}
    if find_spec("apps.annual.chronicle"):
        from .chronicle import chronicle

        calendar = chronicle()
    weather = files("arthexis").joinpath("weather1967.json")
    stations = (
        json.loads(weather.read_text(encoding="utf8")) if weather.is_file() else []
    )
    extras = {}
    if hasattr(models, "AlmanacNote"):
        from .supplements import supplements

        extras = supplements()
    births = {}
    if hasattr(models, "NotableBirth"):
        from .press import birthdays

        births = birthdays()
    ads = {}
    if hasattr(models, "PeriodProduct"):
        from .products import placements

        ads = placements().get("schedule", {})
    return calendar, stations, extras, births, ads


def coverage(*, threshold=2, actor=None, campaign_id=None):
    """Return 365 priority rows. Private counts require current owner and one campaign."""
    if type(threshold) is not int or threshold < 0:
        raise ValueError("Expected a nonnegative threshold")
    layers = {}
    if campaign_id is not None:
        if not (
            actor and actor.is_authenticated and actor.is_active and actor.is_superuser
        ):
            raise PermissionDenied
        state = OwnerState.objects.filter(
            owner=actor, owner__is_active=True, owner__is_superuser=True
        ).first()
        if not state or not scope(state).filter(pk=campaign_id).exists():
            raise PermissionDenied
        layers = {"fiction": 0, "altered": 0, "campaign_drafts": 0}
    result = {}
    for offset in range(365):
        day = START + timedelta(days=offset)
        result[day] = {"date": day.isoformat(), **dict.fromkeys(FIELDS, 0), **layers}

    # Count a revision once, even when it has several citations.
    base = models.Revision.objects.filter(
        article__campaign=None, article__original=None
    )
    live = base.filter(
        number=F("article__published"), review__isnull=False, citation__isnull=False
    )
    columns = {}
    if hasattr(models, "ColumnPlacement"):
        columns = {
            pk: (kind, end)
            for pk, kind, end in models.ColumnPlacement.objects.filter(
                article__campaign=None
            ).values_list("article_id", "column", "through")
        }
    seen = set()
    for pk, day, section, title, body, genre in live.values_list(
        "article_id",
        "article__edition_id",
        "category__name",
        "title",
        "body",
        "pressrecord__genre",
    ).distinct():
        if genre == "profile":
            result[day]["profiles"] += 1
            continue
        if pk in columns:
            kind, end = columns[pk]
            while day <= (end or day) and day in result:
                result[day]["notices" if kind == "notice" else "local"] += 1
                if not end:
                    break
                day += timedelta(days=1)
            continue
        if section == "Juegos y pasatiempos":
            result[day]["games"] += 1
            continue
        result[day]["articles"] += 1
        signature = (
            day,
            " ".join(title.casefold().split()),
            " ".join(body.casefold().split()),
        )
        if signature not in seen:
            result[day]["unique_news"] += 1
            seen.add(signature)
    for day in base.filter(
        number=F("article__version"), number__gt=F("article__published")
    ).values_list("article__edition_id", flat=True):
        result[day]["drafts"] += 1
    if layers:
        private = models.Revision.objects.filter(
            article__campaign_id=campaign_id,
            article__campaign__owner=actor,
            article__campaign__epoch=state.epoch,
        )
        for day, original in private.filter(
            number=F("article__published"), review__isnull=False
        ).values_list("article__edition_id", "article__original_id"):
            result[day]["altered" if original else "fiction"] += 1
        for day in private.filter(
            number=F("article__version"), number__gt=F("article__published")
        ).values_list("article__edition_id", flat=True):
            result[day]["campaign_drafts"] += 1

    calendar, stations, extras, births, ads = _references()
    listings = Counter(models.Listing.objects.values_list("period", flat=True))
    for day, row in result.items():
        key = day.isoformat()[5:]
        extra = extras.get(key, {})
        row.update(
            active_events=len(
                {e["id"] for e in calendar.get(key, {}).get("events", [])}
            ),
            listings=listings[key],
            films=len(extra.get("films", [])),
            stations=sum(s["days"].get(key) is not None for s in stations),
            feasts=int("feast" in extra),
            anniversaries=int("memory" in extra),
            births=len(births.get(key, [])),
            ads=int(key in ads),
            draws=len(extra.get("draws", [])),
            below=int(row["unique_news"] < threshold),
        )
    return sorted(
        result.values(),
        key=lambda r: (r["unique_news"], r["active_events"], r["listings"], r["date"]),
    )


def summary(rows):
    """Summarize the actual issue distribution, including zero days."""
    counts = [r["unique_news"] for r in rows]
    return {
        "min": min(counts),
        "max": max(counts),
        "median": median(counts),
        "below": sum(r["below"] for r in rows),
    }
