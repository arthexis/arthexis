"""Frozen #862 import. Never use the seed to replace corrected copy."""
import json
from datetime import date
from importlib.resources import files

from django.apps import apps
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.annual.chronicles import ADDITIONS, EIGHTH_BATCH, ELEVENTH_BATCH, FIFTH_BATCH, FOURTH_BATCH, NINTH_BATCH, SECOND_BATCH, SEVENTH_BATCH, SIXTH_BATCH, TENTH_BATCH, THIRD_BATCH, TWELFTH_BATCH, THIRTEENTH_BATCH, FOURTEENTH_BATCH, FIFTEENTH_BATCH, SIXTEENTH_BATCH, SEVENTEENTH_BATCH, EIGHTEENTH_BATCH, NINETEENTH_BATCH, TWENTIETH_BATCH, TWENTY_FIRST_BATCH, TWENTY_SECOND_BATCH, TWENTY_THIRD_BATCH, TWENTY_FOURTH_BATCH, TWENTY_FIFTH_BATCH, TWENTY_SIXTH_BATCH, TWENTY_SEVENTH_BATCH, TWENTY_EIGHTH_BATCH, TWENTY_NINTH_BATCH, THIRTIETH_BATCH, THIRTY_FIRST_BATCH, THIRTY_SECOND_BATCH, THIRTY_THIRD_BATCH, THIRTY_FOURTH_BATCH, THIRTY_FIFTH_BATCH, THIRTY_SIXTH_BATCH, THIRTY_SEVENTH_BATCH, THIRTY_EIGHTH_BATCH, THIRTY_NINTH_BATCH, expanded
from apps.annual.focus_v1 import backfill
from apps.annual.selection import selection
from apps.annual import tlatelolco


def source():
    """Canonical imports for both database seeding and the bundled reader."""
    data = json.loads(files("arthexis").joinpath("annual.json").read_text(encoding="utf8"))
    stories = [(date.fromisoformat("1967-" + key), f"862/1967-{key}/{i}", row)
               for key, rows in data["days"].items() for i, row in enumerate(rows)]
    stories.extend((date.fromisoformat("1967-" + key), f"review34/1967-{key}", row)
                   for key, row in selection().items())
    stories.extend((date.fromisoformat("1967-" + key), f"chronicle/1967-{key}", row)
                   for key, row in ADDITIONS.items())
    batch_notes = {}
    for label, records in (
        ("Historical chronicles XIII", THIRTEENTH_BATCH),
        ("Historical chronicles XIV", FOURTEENTH_BATCH),
        ("Historical chronicles XV", FIFTEENTH_BATCH),
        ("Historical chronicles XVI", SIXTEENTH_BATCH),
        ("Historical chronicles XVII", SEVENTEENTH_BATCH),
        ("Historical chronicles XVIII", EIGHTEENTH_BATCH),
        ("Historical chronicles XIX", NINETEENTH_BATCH),
        ("Historical chronicles XX", TWENTIETH_BATCH),
        ("Historical chronicles XXI", TWENTY_FIRST_BATCH),
        ("Historical chronicles XXII", TWENTY_SECOND_BATCH),
        ("Historical chronicles XXIII", TWENTY_THIRD_BATCH),
        ("Historical chronicles XXIV", TWENTY_FOURTH_BATCH),
        ("Historical chronicles XXV", TWENTY_FIFTH_BATCH),
        ("Historical chronicles XXVI", TWENTY_SIXTH_BATCH),
        ("Historical chronicles XXVII", TWENTY_SEVENTH_BATCH),
        ("Historical chronicles XXVIII", TWENTY_EIGHTH_BATCH),
        ("Historical chronicles XXIX", TWENTY_NINTH_BATCH),
        ("Historical chronicles XXX", THIRTIETH_BATCH),
        ("Historical chronicles XXXI", THIRTY_FIRST_BATCH),
        ("Historical chronicles XXXII", THIRTY_SECOND_BATCH),
        ("Historical chronicles XXXIII", THIRTY_THIRD_BATCH),
        ("Historical chronicles XXXIV", THIRTY_FOURTH_BATCH),
        ("Historical chronicles XXXV", THIRTY_FIFTH_BATCH),
        ("Historical chronicles XXXVI", THIRTY_SIXTH_BATCH),
        ("Historical chronicles XXXVII", THIRTY_SEVENTH_BATCH),
        ("Historical chronicles XXXVIII", THIRTY_EIGHTH_BATCH),
        ("Historical chronicles XXXIX", THIRTY_NINTH_BATCH),
    ):
        for (key, slug), row in records.items():
            day = date.fromisoformat("1967-" + key)
            seed_key = f"chronicle/{day}/{slug}"
            if seed_key in batch_notes:
                raise ValueError(f"Duplicate chronicle: {seed_key}")
            batch_notes[seed_key] = label
            stories.append((day, seed_key, row))
    updates = {f"review34/1967-{key}": ("Historical chronicles I", row)
               for key, row in expanded().items()}
    originals = {seed: row for _, seed, row in stories}
    for seed, patch in tlatelolco.EXPANSIONS.items():
        original = originals[seed]
        if original["title"] != patch["title"]:
            raise ValueError(f"Unexpected original for {seed}")
        updates[seed] = (tlatelolco.LABEL, {
            **original, **patch, "refs": original["refs"] + patch["refs"],
        })
    notes = {key: (
        batch_notes[key] if key in batch_notes else
        "Historical chronicles XII" if key.startswith("chronicle/") and day.isoformat()[5:] in TWELFTH_BATCH else
        "Historical chronicles XI" if key.startswith("chronicle/") and day.isoformat()[5:] in ELEVENTH_BATCH else
        "Historical chronicles X" if key.startswith("chronicle/") and day.isoformat()[5:] in TENTH_BATCH else
        "Historical chronicles IX" if key.startswith("chronicle/") and day.isoformat()[5:] in NINTH_BATCH else
        "Historical chronicles VIII" if key.startswith("chronicle/") and day.isoformat()[5:] in EIGHTH_BATCH else
        "Historical chronicles VII" if key.startswith("chronicle/") and day.isoformat()[5:] in SEVENTH_BATCH else
        "Historical chronicles VI" if key.startswith("chronicle/") and day.isoformat()[5:] in SIXTH_BATCH else
        "Historical chronicles V" if key.startswith("chronicle/") and day.isoformat()[5:] in FIFTH_BATCH else
        "Historical chronicles IV" if key.startswith("chronicle/") and day.isoformat()[5:] in FOURTH_BATCH else
        "Historical chronicles III" if key.startswith("chronicle/") and day.isoformat()[5:] in THIRD_BATCH else
        "Historical chronicles II" if key.startswith("chronicle/") and day.isoformat()[5:] in SECOND_BATCH else
        "Historical chronicles I" if key.startswith("chronicle/") else
        "Approved selection of 34" if "credit" in row else "Published in #862"
    ) for day, key, row in stories}
    if len(notes) != len(stories):
        raise ValueError("Duplicate seed identity")
    from apps.annual.models import POLARITY_CODES

    for key, original in originals.items():
        if key in updates:
            label, patch = updates[key]
            if "polarity" in original and "polarity" not in patch:
                patch = {**patch, "polarity": original["polarity"]}
                updates[key] = (label, patch)
        for row in (original, updates.get(key, (None, {}))[1]):
            if "polarity" in row and row["polarity"] not in POLARITY_CODES[1:]:
                raise ValueError(f"Invalid polarity for {key}")
    return data, stories, notes, updates


@transaction.atomic
def seed(registry=apps):
    """Add missing records without changing existing publications."""

    def table(name):
        return registry.get_model("annual", name)._base_manager

    def lookup(name, field, values):
        model = table(name)
        seen = dict(model.values_list(field, "pk"))
        model.bulk_create([model.model(**{field: v}) for v in sorted(values - seen.keys())])
        return dict(model.values_list(field, "pk"))

    data, stories, notes, updates = source()
    listings = [(key, i, row) for key, rows in data["agenda"].items()
                for i, row in enumerate(rows)]
    lookup("Edition", "day", {day for day, _, _ in stories})
    places = lookup("Place", "name", {r["place"] for _, _, r in stories}
                    | {r["p"] for _, _, r in listings})
    categories = lookup("Category", "name", {r["section"] for _, _, r in stories})
    sources = lookup("Source", "url", {url for _, _, r in stories for url in r["refs"]}
                     | {r["u"] for _, _, r in listings}
                     | {u for _, row in updates.values() for u in row["refs"]})
    existing = set(table("Article").values_list("seed", flat=True))
    batch = [(day, key, row) for day, key, row in stories if key not in existing]

    def insert(name, rows):
        qs = table(name)
        return qs.bulk_create([qs.model(**row) for row in rows])

    articles = insert("Article", ({"edition_id": day, "seed": key, "version": 1, "published": 1}
                                  for day, key, _ in batch))
    revisions = insert("Revision", (
        {"article_id": a.pk, "number": 1, "title": r["title"], "body": r["body"],
             "place_id": places[r["place"]], "category_id": categories[r["section"]],
             **({"polarity": r["polarity"]} if "polarity" in r else {}),
             "provenance": r.get("credit", key)} for a, (_, key, r) in zip(articles, batch)))
    insert("Citation", ({"revision_id": v.pk, "source_id": sources[url]}
                        for v, (_, _, r) in zip(revisions, batch) for url in r["refs"]))
    insert("Review", ({"revision_id": v.pk, "note": notes[key]}
                      for v, (_, key, _) in zip(revisions, batch)))
    # Append only to the unchanged, reviewed first printing. Never supersede an editor.
    for day, key, original in stories:
        if key not in updates:
            continue
        label, copy = updates[key]
        first = table("Revision").filter(
            article__seed=key, article__edition_id=day,
            article__campaign=None, article__original=None, article__version=1,
            article__published=1, number=1, author=None, review__isnull=False,
            title=original["title"], body=original["body"], provenance=original.get("credit", key),
            place__name=original["place"], category__name=original["section"],
        ).first()
        if not first or list(first.citation_set.order_by("pk").values_list("source__url", flat=True)) != original["refs"]:
            continue
        if not table("Article").filter(pk=first.article_id, version=1, published=1).update(
                version=2, published=2):
            continue
        revision = table("Revision").create(
            article_id=first.article_id, number=2, title=first.title, body=copy["body"],
            place_id=first.place_id, category_id=first.category_id, provenance=copy["credit"],
            **({"polarity": copy["polarity"]} if "polarity" in copy else {}))
        insert("Citation", ({"revision_id": revision.pk, "source_id": sources[url]}
                            for url in copy["refs"]))
        table("Review").create(revision_id=revision.pk, note=f"{label} · expansion")
    known = set(table("Listing").values_list("period", "position"))
    insert("Listing", ({"period": k, "position": i, "medium": r["m"], "title": r["t"],
                            "venue": r["v"], "hour": r["h"], "place_id": places[r["p"]],
                            "source_id": sources[r["u"]]}
                       for k, i, r in listings if (k, i) not in known))

    if registry is apps:
        backfill(registry)


class Command(BaseCommand):
    help = "Import #862 and the reviewed supplement without replacing corrections."

    def handle(self, **options):
        seed()
