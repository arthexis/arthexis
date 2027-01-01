from django.core.management.base import BaseCommand

from apps.annual.bitacoras import seed_bitacoras


class Command(BaseCommand):
    help = "Import curated biographical timelines after the historical editions."

    def handle(self, **options):
        pending = seed_bitacoras()
        if pending:
            self.stdout.write(self.style.WARNING(
                f"Bitácoras: {len(pending)} relaciones históricas pendientes de comprobación."
            ))
