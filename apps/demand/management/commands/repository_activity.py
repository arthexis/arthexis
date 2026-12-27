"""Import local owner-attested repository activity without provider credentials."""
from django.db.models import OuterRef, Subquery

from apps.configuration.codec import ConfigurationError
from apps.demand.models import ProductRevision, Repository
from apps.demand.management.catalog_import import CatalogImportCommand
from apps.demand.repository_activity import ingest


class Command(CatalogImportCommand):
    help = "Import bounded GitHub observations from stdin as the confirmed local owner."
    kind = "activity"
    ingest = staticmethod(ingest)

    def add_arguments(self, parser):
        super().add_arguments(parser)
        parser.add_argument("--manifest", action="store_true")

    @staticmethod
    def manifest(owner_epoch):
        latest = ProductRevision.objects.filter(product_id=OuterRef("product_id")).order_by("-number")
        revisions = ProductRevision.objects.filter(id=Subquery(latest.values("id")[:1]))
        repositories = list(Repository.objects.filter(
            productcomponent__revision__in=revisions, provider="github-inventory-v1",
            enabled=False).exclude(repositoryretirement__state="completed").distinct().order_by("name").values("name", "external_id")[:201])
        if len(repositories) > 200:
            raise ConfigurationError("Catalog scope exceeds sync bounds or is empty.")
        uncertain = set(Repository.objects.filter(repositoryretirement__state="uncertain").values_list("external_id", flat=True))
        return {"repositories": repositories, "owner_epoch": owner_epoch,
                  "activity_repositories": [r for r in repositories if r["external_id"] not in uncertain]}
