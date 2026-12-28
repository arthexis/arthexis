"""Stage review files from a source checkout. Never sign or publish them."""

import json
from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.annual.models import (
    Article,
    Category,
    Citation,
    Edition,
    Place,
    Revision,
    Source,
)


class Command(BaseCommand):
    help = "Stage annual dispatches for individual review."

    @transaction.atomic
    def handle(self, *args, **options):
        root = Path(__file__).resolve().parents[4] / "docs/annual"
        for batch in ("dispatches", "second", "third", "fourth", "sixth"):
            path = root / f"{batch}.json"
            if not path.is_file():
                raise CommandError("Review files require a source checkout")
            for key, row in json.loads(path.read_text(encoding="utf8")).items():
                if batch == "dispatches" and key == "04-22":
                    continue  # Missing facsimile
                issue, _ = Edition.objects.get_or_create(
                    day=date.fromisoformat("1967-" + key)
                )
                article, created = Article.objects.get_or_create(
                    seed=f"desk67/{batch}/{key}",
                    defaults={"edition": issue, "version": 1},
                )
                if not created:
                    continue
                revision = Revision.objects.create(
                    article=article,
                    number=1,
                    title=row["title"],
                    body=row["body"],
                    category=Category.objects.get_or_create(name=row["section"])[0],
                    place=Place.objects.get_or_create(name=row["place"])[0],
                    provenance="Índice del Diario Oficial · síntesis editorial"
                    if batch in {"third", "fourth"}
                    and row["section"] == "Diario Oficial"
                    else "Reconstrucción editorial · fecha del hecho · fuentes posteriores"
                    if batch == "sixth"
                    else f"Redacción · {batch} · ver créditos del lote",
                )
                revision.full_clean(exclude=["author"])
                for url in row["refs"]:
                    source, _ = Source.objects.get_or_create(url=url)
                    source.full_clean()
                    Citation.objects.create(revision=revision, source=source)
