"""Import local owner-attested repository deployment without provider credentials."""
from apps.demand.management.catalog_import import CatalogImportCommand
from apps.demand.repository_deployment import ingest


class Command(CatalogImportCommand):
    help = "Import bounded terminal GWay deployment receipts from stdin as the confirmed local owner."
    kind = "deployment"
    ingest = staticmethod(ingest)
