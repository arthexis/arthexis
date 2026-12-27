"""Read-only public historical coverage. No campaign path from the CLI."""

import csv
import json

from django.core.management.base import BaseCommand, CommandError

from apps.annual.coverage import coverage, summary


class Command(BaseCommand):
    help = "Write all 365 public issue counts to stdout and summary to stderr."
    requires_system_checks = ()

    def add_arguments(self, parser):
        parser.add_argument("--threshold", type=int, default=2)

    def handle(self, *args, **options):
        if options["threshold"] < 0:
            raise CommandError("Threshold must be nonnegative")
        rows = coverage(threshold=options["threshold"])
        self.stderr.write(json.dumps(summary(rows)))
        writer = csv.DictWriter(
            self.stdout, fieldnames=list(rows[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)
