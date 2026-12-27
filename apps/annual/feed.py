"""Project only the reviewed version of each public article."""
import json
from datetime import date, timedelta
from importlib.resources import files

from django.db.models import F, Prefetch

from apps.configuration.codec import ConfigurationError

from .models import Citation, Listing, Revision
from .press import project, records
from .ribbons import segments


def edition(campaign=None):
    """Return the reader's existing compact year format without editorial metadata."""
    days, agenda = {}, {}
    rows = Revision.objects.filter(
        article__campaign__isnull=True, article__original__isnull=True,
        number=F("article__published"), review__isnull=False,
    ).select_related("article", "article__columnplacement", "place", "category").prefetch_related(
        Prefetch("citation_set", queryset=Citation.objects.select_related("source").order_by("pk"))
    ).order_by("article_id")
    if campaign:
        variants = rows.model.objects.filter(
            article__campaign=campaign, number=F("article__published"), review__isnull=False,
        ).select_related("article__original__article__columnplacement", "article__columnplacement", "place", "category").order_by("article_id")
        replacements = {}
        additions = []
        for variant in variants:
            original = variant.article.original
            if original:
                replacements[original.article_id] = variant
            else:
                additions.append(variant)
        rows = [replacements.get(row.article_id, row) for row in rows] + additions
    periods = []
    metadata = records(rows)
    for row in rows:
        key = row.article.edition_id.strftime("%m-%d")
        days.setdefault(key, []).append({
            "title": row.title, "body": row.body, "place": row.place.name, "section": row.category.name,
            "refs": [c.source.url for c in row.citation_set.all()]})
        if row.pk in metadata and (press := project(metadata[row.pk], row)):
            days[key][-1]["press"] = press
        if row.article.campaign_id:
            item = days[key][-1]
            item["kind"] = row.article.kind
            if row.article.original_id:
                source = row.article.original
                item["basis"] = source.number
                for field in ("title", "body"):
                    try:
                        item[field] = segments(item[field], headline=field == "title")
                    except ConfigurationError:
                        # Malformed pre-editor variants must never leak their operands.
                        item[field] = [{"text": "Intervención pendiente de revisión"}]
                item["refs"].extend(source.citation_set.values_list("source__url", flat=True))
        base = row.article.original.article if row.article.original_id else row.article
        placement = getattr(base, "columnplacement", None)
        if placement:
            card = days[key][-1]
            card["column"] = placement.column
            if placement.through and placement.through > base.edition_id:
                card["period"] = [base.edition_id.isoformat(), placement.through.isoformat()]
                periods.append((base.edition_id, placement.through, card))
    for start, end, card in periods:
        for offset in range(1, (end - start).days + 1):
            key = (start + timedelta(days=offset)).isoformat()[5:]
            days.setdefault(key, []).append(card)
    for item in Listing.objects.select_related("place", "source").order_by("position"):
        agenda.setdefault(item.period, []).append({
            "m": item.medium, "t": item.title, "v": item.venue, "h": item.hour,
            "p": item.place.name, "u": item.source.url})
    if len(days) != 365:
        return json.loads(files("arthexis").joinpath("annual.json").read_text(encoding="utf8"))
    return {"days": days, "agenda": agenda}
