"""Project only the reviewed version of each public article."""
from django.db.models import F, Prefetch

from apps.configuration.codec import ConfigurationError

from .archive import bundled
from .chronicles import expanded
from . import tlatelolco
from .models import Citation, Listing, Revision
from .ribbons import segments


def public_revisions():
    """Only reviewed, currently published historical articles."""
    return Revision.objects.filter(
        article__campaign__isnull=True, article__original__isnull=True,
        number=F("article__published"), review__isnull=False,
    )


def anchor(seed, pk=None):
    """A stable fragment across corrected titles and editorial reordering."""
    return "nota-" + (seed.replace("/", "-") if seed else str(pk))


def public_credit(row, updates):
    """Only credit actually exposed in Fuentes can affect public chronology."""
    seed = row.article.seed or ""
    key = row.article.edition_id.isoformat()[5:]
    patch = tlatelolco.EXPANSIONS.get(seed)
    if (patch and row.number == 2 and row.title == patch["title"]
            and row.body == patch["body"] and row.provenance == patch["credit"]):
        return row.provenance
    if (seed.startswith(("review34/", "chronicle/")) and row.number == 1
            or seed.startswith("review34/") and row.number == 2 and key in updates
            and row.body == updates[key]["body"] and row.provenance == updates[key]["credit"]):
        return row.provenance
    return None


def edition(campaign=None, *, anchors=None):
    """Return the reader's existing compact year format without editorial metadata."""
    days, agenda = {}, {}
    updates = expanded()
    rows = public_revisions().select_related("article", "place", "category").prefetch_related(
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
            **({"polarity": row.polarity} if row.polarity else {}),
            "title": row.title, "body": row.body, "place": row.place.name, "section": row.category.name,
            "refs": [c.source.url for c in row.citation_set.all()]})
        seed = row.article.seed or ""
        if anchors is not None:
            anchors.setdefault(key, []).append(anchor(seed, row.article_id))
        credit = public_credit(row, updates)
        if credit:
            days[key][-1]["credit"] = credit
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
        fallback, entries, _ = bundled()
        if anchors is not None:
            anchors.clear()
            for seed, (key, _, _) in entries.items():
                anchors.setdefault(key, []).append(anchor(seed))
        return fallback
    return {"days": days, "agenda": agenda}
