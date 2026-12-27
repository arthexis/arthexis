"""Select a reproducible editorial placement, not a claim of daily inventory."""

from datetime import date, timedelta

from django.core.exceptions import ValidationError

from .models import PeriodProduct


def placements():
    """Project approved, sourced cards in one stable rotation per issue."""
    cards = {}
    schedule = {}
    entries = []
    for row in PeriodProduct.objects.filter(approved=True).order_by("key"):
        try:
            row.full_clean(validate_unique=False, validate_constraints=False)
        except ValidationError:
            continue
        if not all(
            url.startswith("https://")
            for url in [row.source, row.corroboration, row.permission]
            if url
        ):
            continue
        entries.append(row)
    previous = None
    for offset in range(365):
        day = date(1967, 1, 1) + timedelta(days=offset)
        available = [entry for entry in entries if entry.first <= day <= entry.last]
        if not available:
            continue
        originals = [entry for entry in available if entry.authentic]
        pool = originals or available
        selected = pool[offset % len(pool)]
        if previous == selected.pk and len(pool) > 1:
            selected = pool[(offset + 1) % len(pool)]
        previous = selected.pk
        schedule[day.isoformat()[5:]] = selected.key
        if selected.key in cards:
            continue
        cards[selected.key] = {
            "maker": selected.maker,
            "product": selected.product,
            "market": selected.market,
            "text": selected.copy,
            "source": selected.source,
            "evidence": selected.evidence,
            "second": selected.corroboration,
            "rights": selected.rights,
            "permission": selected.permission if selected.authentic else "",
        }
    return {"cards": cards, "schedule": schedule} if cards else {}
