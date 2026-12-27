"""Date-bound public context with no campaign inputs or remote requests."""

from collections import defaultdict
from datetime import date, timedelta
from urllib.parse import urlencode

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db.models import Prefetch

from .models import AlmanacNote, FilmOpening, HistoricalDraw, HistoricalPrize


def _valid(url):
    try:
        URLValidator(schemes=["https"])(url)
    except ValidationError:
        return False
    return True


def supplements():
    """Only approved evidence is projected. Keys are always Gregorian."""
    days = defaultdict(dict)
    for note in AlmanacNote.objects.filter(approved=True).order_by("issue", "kind"):
        if not _valid(note.source):
            continue
        entry = {"year": note.year, "summary": note.summary, "source": note.source}
        if note.kind == "feast" and note.passages:
            entry["passages"] = note.passages
            entry["url"] = "https://www.biblegateway.com/passage/?" + urlencode(
                {"search": note.passages, "version": "DHH"}
            )
        days[note.issue.isoformat()[5:]][note.kind] = entry

    prizes = HistoricalPrize.objects.filter(approved=True).order_by("pk")
    for draw in (
        HistoricalDraw.objects.filter(approved=True)
        .order_by("issue", "series", "number")
        .prefetch_related(Prefetch("prizes", queryset=prizes))
    ):
        if not _valid(draw.source):
            continue
        rows = [
            {"label": p.label, "ticket": p.ticket, "pesos": p.pesos, "source": p.source}
            for p in draw.prizes.all()
            if _valid(p.source)
        ]
        days[draw.issue.isoformat()[5:]].setdefault("draws", []).append(
            {
                "series": draw.series,
                "number": draw.number,
                "source": draw.source,
                "prizes": rows,
            }
        )

    for opening in (
        FilmOpening.objects.filter(approved=True)
        .select_related("film")
        .order_by("start", "territory", "film_id")
    ):
        if not _valid(opening.source):
            continue
        day = opening.start
        end = opening.last_confirmed or day + timedelta(days=13)
        while day <= min(end, date(1967, 12, 31)):
            days[day.isoformat()[5:]].setdefault("films", []).append(
                {
                    "original": opening.film.original,
                    "title": opening.local_title,
                    "note": opening.film.note,
                    "territory": opening.territory,
                    "start": opening.start.strftime("%d/%m/%Y"),
                    "source": opening.source,
                    "estimated": day != opening.start
                    and opening.last_confirmed is None,
                }
            )
            day += timedelta(days=1)
    return dict(days)
