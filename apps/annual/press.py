"""Attach attribution only to its reviewed, unaltered source revision."""

from urllib.parse import urlsplit

from django.db.models import Prefetch

from .models import PressCredit, PressRecord


def _biography(value):
    try:
        url = urlsplit(value)
    except ValueError:
        return ""
    if (
        url.scheme == "https"
        and url.netloc in {"es.wikipedia.org", "en.wikipedia.org"}
        and url.path.startswith("/wiki/")
        and not url.query
        and not url.fragment
        and not any(c.isspace() for c in value)
    ):
        return value
    return ""


def records(rows):
    """Avoid credits for private, superseded or substituted rows."""
    ids = [
        r.pk
        for r in rows
        if not r.article.campaign_id and r.number == r.article.published
    ]
    credits = PressCredit.objects.select_related("identity").order_by("position")
    return {
        r.revision_id: r
        for r in PressRecord.objects.filter(revision_id__in=ids).prefetch_related(
            Prefetch("presscredit_set", queryset=credits)
        )
    }


def project(record, row):
    if (
        row.article.campaign_id
        or record.revision_id != row.pk
        or record.issued != row.article.edition_id
    ):
        return None
    result = {
        "issued": record.issued.isoformat(),
        "outlet": record.outlet,
        "country": record.country,
        "headline": record.headline,
        "locator": record.locator,
        "genre": record.get_genre_display(),
        "evidence": record.evidence,
        "start": record.event_start,
        "end": record.event_end,
        "authors": [],
        "parts": [],
    }
    cursor = 0
    for credit in record.presscredit_set.all():
        link = _biography(credit.identity.wikipedia)
        if credit.role == "signature":
            result["authors"].append({"text": credit.printed, "url": link})
        elif (
            credit.role == "mention"
            and link
            and credit.printed
            and credit.position >= cursor
            and row.body.startswith(credit.printed, credit.position)
        ):
            result["parts"].extend(
                [
                    {"text": row.body[cursor : credit.position]},
                    {"text": credit.printed, "url": link},
                ]
            )
            cursor = credit.position + len(credit.printed)
    result["parts"].append({"text": row.body[cursor:]})
    return result


def birthdays():
    """Select only confirmed, editorially approved birth dates known before the issue."""
    from django.core.exceptions import ValidationError
    from django.core.validators import URLValidator

    from .models import NotableBirth

    days = {}
    for birth in (
        NotableBirth.objects.filter(
            approved=True, confirmed=True, identity__agency=False
        )
        .select_related("identity")
        .order_by("born", "pk")
    ):
        key = birth.born.isoformat()[5:]
        if key == "02-29" or len(days.get(key, [])) >= 3:
            continue
        try:
            URLValidator(schemes=["https"])(birth.source)
        except ValidationError:
            continue
        days.setdefault(key, []).append(
            {
                "name": birth.identity.name,
                "link": _biography(birth.identity.wikipedia),
                "year": birth.born.year,
                "summary": birth.summary,
                "source": birth.source,
            }
        )
    return days
