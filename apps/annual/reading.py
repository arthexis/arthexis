"""Progress operations shared by Workbench and the authenticated provider."""

from django.db.models import F
from django.utils import timezone

from apps.governance.services import GovernanceConflict

from .almanac import almanac, coverage
from .feed import edition
from .editor import parse, require
from .models import DayReview


def scoped(state):
    return DayReview.objects.filter(owner=state.owner, epoch=state.epoch)


def progress(state, day):
    """Read notes for one day without creating a row for a pending issue."""
    record = scoped(state).filter(edition_id=parse(day)).first()
    return {
        "day": day, "version": record.version if record else 0,
        "status": record.status if record else "pending",
        "notes": record.notes if record else "",
    }


def mark_day(state, day, expected, status, notes):
    """Record a manual review under the owner lock without changing any article."""
    date = parse(day)
    require(status in dict(DayReview.STATES) and len(notes) <= 4000)
    rows = scoped(state).filter(edition_id=date)
    if not expected and not rows.exists():
        DayReview.objects.create(
            owner=state.owner, epoch=state.epoch, edition_id=date,
            version=1, status=status, notes=notes,
        )
    elif not rows.filter(version=expected).update(
        version=F("version") + 1, status=status, notes=notes, updated=timezone.now()
    ):
        raise GovernanceConflict("Stale day review.")
    return progress(state, day)


def density(state, day):
    """Count a single public issue, never including private variants or drafts."""
    parse(day)
    row = next(r for r in coverage(edition(), almanac()) if r["fecha"] == day)
    return {key: row[key] for key in (
        "noticias", "dof", "otras", "semblanzas", "guia_diaria", "en_curso",
        "efemerides", "nacimientos", "santoral_dhh", "peliculas", "juegos",
    )}
