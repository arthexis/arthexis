"""Frozen #862 import. Never use the seed to replace corrected copy."""
import json
from datetime import date
from importlib.resources import files

from django.apps import apps
from django.core.management.base import BaseCommand
from django.db import transaction


@transaction.atomic
def seed():
    """Add missing records without changing existing publications."""

    def table(name):
        return apps.get_model("annual", name)._base_manager

    def lookup(name, field, values):
        model = table(name)
        seen = dict(model.values_list(field, "pk"))
        model.bulk_create([model.model(**{field: v}) for v in sorted(values - seen.keys())])
        return dict(model.values_list(field, "pk"))

    data = json.loads(files("arthexis").joinpath("annual.json").read_text(encoding="utf8"))
    stories = [(date.fromisoformat("1967-" + key), i, row)
               for key, rows in data["days"].items() for i, row in enumerate(rows)]
    listings = [(key, i, row) for key, rows in data["agenda"].items()
                for i, row in enumerate(rows)]
    lookup("Edition", "day", {day for day, _, _ in stories})
    places = lookup("Place", "name", {r["place"] for _, _, r in stories}
                    | {r["p"] for _, _, r in listings})
    categories = lookup("Category", "name", {r["section"] for _, _, r in stories})
    sources = lookup("Source", "url", {url for _, _, r in stories for url in r["refs"]}
                     | {r["u"] for _, _, r in listings})
    existing = set(table("Article").values_list("seed", flat=True))
    batch = [(day, f"862/{day}/{i}", row) for day, i, row in stories
             if f"862/{day}/{i}" not in existing]

    def insert(name, rows):
        qs = table(name)
        return qs.bulk_create([qs.model(**row) for row in rows])

    articles = insert("Article", ({"edition_id": day, "seed": key, "version": 1, "published": 1}
                                  for day, key, _ in batch))
    revisions = insert("Revision", (
        {"article_id": a.pk, "number": 1, "title": r["title"], "body": r["body"],
             "place_id": places[r["place"]], "category_id": categories[r["section"]],
             "provenance": key} for a, (_, key, r) in zip(articles, batch)))
    insert("Citation", ({"revision_id": v.pk, "source_id": sources[url]}
                        for v, (_, _, r) in zip(revisions, batch) for url in r["refs"]))
    insert("Review", ({"revision_id": v.pk, "note": "Published in #862"} for v in revisions))
    known = set(table("Listing").values_list("period", "position"))
    insert("Listing", ({"period": k, "position": i, "medium": r["m"], "title": r["t"],
                            "venue": r["v"], "hour": r["h"], "place_id": places[r["p"]],
                            "source_id": sources[r["u"]]}
                       for k, i, r in listings if (k, i) not in known))


class Command(BaseCommand):
    help = "Import the frozen #862 edition without replacing corrections."

    def handle(self, **options):
        seed()
