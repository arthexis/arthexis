"""Read-only editorial chronology of the public newspaper."""
from dataclasses import dataclass
from datetime import date, datetime

from django.db.models import F, Prefetch

from .archive import SELECTION, archive
from .feed import anchor, public_revisions
from .models import Citation, Revision


@dataclass(frozen=True)
class Entry:
    day: date
    title: str
    section: str
    fragment: str
    updated: datetime
    imported: bool


def _changes(ids):
    """Ignore drafts and identical republications, including identical source lists."""
    revisions = Revision.objects.filter(
        article_id__in=ids, number__lte=F("article__published"), review__isnull=False,
    ).select_related("review").prefetch_related(
        Prefetch("citation_set", queryset=Citation.objects.order_by("pk"))
    ).order_by("article_id", "number")
    last = {}
    changes = {}
    for row in revisions:
        signature = (row.title, row.body, row.place_id, row.category_id,
                     tuple(c.source_id for c in row.citation_set.all()))
        if last.get(row.article_id) != signature:
            last[row.article_id] = signature
            changes[row.article_id] = row
    return changes


def updates():
    """Use the same all-or-nothing fallback as the reader, without writing on GET."""
    _, records = archive()
    rows = list(public_revisions().select_related("article", "category", "review"))
    if len({r.article.edition_id for r in rows}) != 365:
        entries = [
            Entry(date.fromisoformat("1967-" + day), item["title"], item["section"],
                  anchor(seed), when, True)
            for seed, (day, item, when) in records.items()
        ]
    else:
        changes = _changes([r.article_id for r in rows if r.number > 1])
        entries = []
        for row in rows:
            article = row.article
            change = changes.get(row.article_id, row)
            imported = (
                article.seed in records and change.review.reviewer_id is None
                and change.author_id is None and (
                    change.number == 1 or
                    (change.number == 2 and change.review.note == "Historical chronicles I · expansion")
                )
            )
            when = change.review.created
            if imported:
                when = records[article.seed][2]
                if article.seed.startswith("review34/") and change.number == 1:
                    when = SELECTION
            entries.append(Entry(article.edition_id, row.title, row.category.name,
                                 anchor(article.seed, article.pk), when, imported))
    return sorted(entries, key=lambda item: (item.updated, item.fragment), reverse=True)
