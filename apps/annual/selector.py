"""Read-only, visible-card evidence over a frozen public edition."""

import hashlib
import json
import re
import unicodedata
from importlib.resources import files
from itertools import product

from django.db.models import Prefetch

from .models import Citation, Listing, Revision

SNAPSHOT = "dfa92ebdecd4668cca777aab2ecdc4ad5cdfd68bdd2790a20d63ec1f4983ef4f"
CARDS = tuple(
    suit + rank if suit + rank != "CQ" else "CQ-2"
    for suit in "DHCV"
    for rank in ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
) + tuple(f"JOKER-{i}" for i in range(1, 5))


def normalize(cards):
    if len(cards) != 3 or not all(c in CARDS for c in cards) or len(set(cards)) != 3:
        raise ValueError
    return tuple(sorted(cards, key=CARDS.index))


def records(data, namespace):
    for kind in ("days", "agenda"):
        for period, rows in data[kind].items():
            for index, row in enumerate(rows):
                listing = kind == "agenda"
                key = f"{period}.{'a' if listing else ''}{index}"
                identity = json.dumps([kind, period, row], sort_keys=True).encode()
                digest = hashlib.sha256(identity).hexdigest()
                yield (
                    key,
                    {
                        "uid": f"{namespace}/{digest}",
                        "period": period,
                        "listing": listing,
                        "title": row["t" if listing else "title"],
                        "place": row["p" if listing else "place"],
                        "refs": [row["u"]] if listing else row["refs"],
                        "copy": row["m"] + " " + row["v"] if listing else row["body"],
                        "row": row,
                        "position": index,
                    },
                )


def live_records():
    """Resolve legacy coordinates only inside their exact blob and reviewed first revision."""
    raw = files("arthexis").joinpath("annual.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != SNAPSHOT:
        return {}
    revisions = (
        Revision.objects.filter(
            article__campaign=None,
            article__original=None,
            article__published=1,
            number=1,
            review__isnull=False,
            article__seed__startswith="862/",
        )
        .select_related("article", "place", "category")
        .prefetch_related(
            Prefetch(
                "citation_set",
                queryset=Citation.objects.select_related("source").order_by("pk"),
            )
        )
    )
    articles = {r.article.seed: r for r in revisions}
    listings = {
        (r.period, r.position): r
        for r in Listing.objects.select_related("place", "source")
    }
    resolved = {}
    for key, doc in records(json.loads(raw), "862"):
        period, pos = doc["period"], doc["position"]
        if doc["listing"]:
            item = listings.get((period, pos))
            if not item:
                continue
            current = {
                "t": item.title,
                "p": item.place.name,
                "u": item.source.url,
                "h": item.hour,
                "m": item.medium,
                "v": item.venue,
            }
        else:
            seed = f"862/1967-{period}/{pos}"
            rev = articles.get(seed)
            if (
                not rev
                or rev.provenance != seed
                or str(rev.article.edition_id) != "1967-" + period
            ):
                continue
            current = {
                "title": rev.title,
                "place": rev.place.name,
                "body": rev.body,
                "section": rev.category.name,
                "refs": [c.source.url for c in rev.citation_set.all()],
            }
        if (
            current == doc["row"]
            and doc["refs"]
            and all(u.startswith("https://") for u in doc["refs"])
        ):
            resolved[key] = doc
    return resolved


def words(text):
    ascii_text = (
        unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    )
    return sorted(set(re.findall("[a-z0-9]+", ascii_text)))


def hits(fields, clues):
    return [
        (score, word)
        for score, terms in fields
        for word in terms
        if any(
            word in (root, root + "s", root + "es")
            or (len(root) >= 5 and root != "metro" and word.startswith(root))
            for root in clues
        )
    ]


def lookup(cards, registry, docs):
    """A curated pointer is independent of automatic, distinct-word evidence."""
    key = normalize(cards)
    if registry["snapshot"] != SNAPSHOT or tuple(registry["terms"]) != CARDS:
        raise ValueError
    manual = registry["reviewed"].get("|".join(key))
    reviewed = docs.get(manual)
    ranked = []
    for code, doc in docs.items():
        fields = [(3, words(doc["title"])), (2, words(doc["copy"]))]
        options = [hits(fields, registry["terms"][card]) for card in key]
        assignments = (
            choice for choice in product(*options) if len({w for _, w in choice}) == 3
        )
        evidence = max(
            assignments, key=lambda row: sum(s for s, _ in row), default=None
        )
        if evidence:
            score = sum(s for s, _ in evidence)
            ranked.append(
                {
                    "doc": doc,
                    "code": code,
                    "score": score,
                    "level": "media" if score >= 8 else "baja",
                    "evidence": list(zip(key, evidence)),
                }
            )
    ranked.sort(key=lambda item: (-item["score"], item["code"]))
    ambiguous = len(ranked) > 1 and ranked[0]["score"] == ranked[1]["score"]
    if reviewed and ranked and ranked[0]["code"] != manual:
        ambiguous = True
    return {
        "reviewed": reviewed,
        "unavailable": bool(manual and not reviewed),
        "ranked": ranked[:3],
        "total": len(ranked),
        "ambiguous": ambiguous,
    }


def private_index(snapshot, terms, pointers):
    """Assemble a private setting from visible clues and reviewed legacy IDs only."""
    if snapshot != SNAPSHOT or set(terms) != set(CARDS):
        raise ValueError
    reviewed = {}
    for cards, code in pointers:
        key = "|".join(normalize(cards))
        if key in reviewed or not re.fullmatch(r"\d{2}(?:-\d{2})?\.a?\d+", code):
            raise ValueError
        reviewed[key] = code
    return {
        "snapshot": snapshot,
        "terms": {card: tuple(terms[card]) for card in CARDS},
        "reviewed": reviewed,
    }
