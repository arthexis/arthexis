"""Import local owner-attested repository runtime without provider credentials."""
from apps.demand.management.catalog_import import CatalogImportCommand
from apps.demand.repository_runtime import ingest


class Command(CatalogImportCommand):
    help = "Import bounded fresh runtime observations from stdin as the confirmed local owner."
    kind = "runtime"
    ingest = staticmethod(ingest)
