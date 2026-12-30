"""Project only the reviewed version of each public article."""
import json
from importlib.resources import files

from django.db.models import F, Prefetch

from apps.configuration.codec import ConfigurationError

from .chronicles import ADDITIONS, FIFTEENTH_BATCH, FOURTEENTH_BATCH, THIRTEENTH_BATCH, SIXTEENTH_BATCH, SEVENTEENTH_BATCH, EIGHTEENTH_BATCH, NINETEENTH_BATCH, TWENTIETH_BATCH, TWENTY_FIRST_BATCH, TWENTY_SECOND_BATCH, TWENTY_THIRD_BATCH, TWENTY_FOURTH_BATCH, TWENTY_FIFTH_BATCH, expanded
from .models import Citation, Listing, Revision
from .ribbons import segments
from .selection import selection


def edition(campaign=None):
    """Return the reader's existing compact year format without editorial metadata."""
    days, agenda = {}, {}
    updates = expanded()
    rows = Revision.objects.filter(
        article__campaign__isnull=True, article__original__isnull=True,
        number=F("article__published"), review__isnull=False,
    ).select_related("article", "place", "category").prefetch_related(
        Prefetch("citation_set", queryset=Citation.objects.select_related("source").order_by("pk"))
    ).order_by("article_id")
    if campaign:
        variants = rows.model.objects.filter(
            article__campaign=campaign, number=F("article__published"), review__isnull=False,
        ).select_related("article__original__article", "place", "category").order_by("article_id")
        replacements = {}
        additions = []
        for variant in variants:
            original = variant.article.original
            if original:
                replacements[original.article_id] = variant
            else:
                additions.append(variant)
        rows = [replacements.get(row.article_id, row) for row in rows] + additions
    for row in rows:
        key = row.article.edition_id.strftime("%m-%d")
        days.setdefault(key, []).append({
            "title": row.title, "body": row.body, "place": row.place.name, "section": row.category.name,
            "refs": [c.source.url for c in row.citation_set.all()]})
        seed = row.article.seed or ""
        if (seed.startswith(("review34/", "chronicle/")) and row.number == 1
                or seed.startswith("review34/") and row.number == 2 and key in updates
                and row.body == updates[key]["body"] and row.provenance == updates[key]["credit"]):
            days[key][-1]["credit"] = row.provenance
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
    for item in Listing.objects.select_related("place", "source").order_by("position"):
        agenda.setdefault(item.period, []).append({
            "m": item.medium, "t": item.title, "v": item.venue, "h": item.hour,
            "p": item.place.name, "u": item.source.url})
    if len(days) != 365:
        fallback = json.loads(files("arthexis").joinpath("annual.json").read_text(encoding="utf8"))
        for key, item in (selection() | updates).items():
            fallback["days"][key].append(item)
        for key, item in ADDITIONS.items():
            fallback["days"][key].append(item)
        for batch in (THIRTEENTH_BATCH, FOURTEENTH_BATCH, FIFTEENTH_BATCH, SIXTEENTH_BATCH, SEVENTEENTH_BATCH, EIGHTEENTH_BATCH, NINETEENTH_BATCH, TWENTIETH_BATCH, TWENTY_FIRST_BATCH, TWENTY_SECOND_BATCH, TWENTY_THIRD_BATCH, TWENTY_FOURTH_BATCH, TWENTY_FIFTH_BATCH):
            for (key, _slug), item in batch.items():
                fallback["days"][key].append(item)
        return fallback
    return {"days": days, "agenda": agenda}
