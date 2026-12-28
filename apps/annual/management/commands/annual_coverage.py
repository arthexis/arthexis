"""Report public editorial gaps without exposing private layers."""
import csv

from django.core.management.base import BaseCommand

from apps.annual.almanac import almanac, coverage
from apps.annual.feed import edition


class Command(BaseCommand):
    help = "CSV for 365 public issues. Prioritize sparse issues without daily listings."

    def add_arguments(self, parser):
        parser.add_argument("--below", type=int, default=2)

    def handle(self, *args, **options):
        rows = list(coverage(edition(), almanac()))
        writer = csv.DictWriter(self.stdout, fieldnames=["prioridad", *rows[0]], lineterminator="\n")
        writer.writeheader()
        for row in sorted(rows, key=lambda r: (r["noticias"], r["guia_diaria"], r["fecha"])):
            priority = "B" if row["guia_diaria"] else "A"
            writer.writerow(dict(row, prioridad=priority if row["noticias"] < options["below"] else ""))
