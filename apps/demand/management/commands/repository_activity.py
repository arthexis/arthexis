"""Import local owner-attested repository activity without provider credentials."""
import sys

from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import PermissionDenied
from apps.configuration.codec import loads, canonical_json, ConfigurationError
from apps.governance.models import OwnerState
from apps.governance.services import local_operation, GovernanceConflict
from apps.demand.repository_activity import ingest
from apps.demand.models import ProductRevision, Repository
from django.db.models import OuterRef, Subquery


class Command(BaseCommand):
    help = "Import bounded GitHub observations from stdin as the confirmed local owner."

    def add_arguments(self, parser):
        parser.add_argument("--owner-id", type=int, required=True)
        parser.add_argument("--owner-epoch", type=int, required=True)
        parser.add_argument("--confirm-local-operator", action="store_true")
        parser.add_argument("--manifest", action="store_true")

    def handle(self, *args, **options):
        if not options["confirm_local_operator"]:
            raise CommandError("Local operator confirmation required.")
        try:
            rows = None if options["manifest"] else loads(sys.stdin.read(128 * 1024 + 1))
            state = OwnerState.objects.get(pk=1)
            if (state.owner_id, state.epoch) != (options["owner_id"], options["owner_epoch"]):
                raise PermissionDenied("Owner epoch changed.")
            with local_operation(actor=state.owner, operation="repository.activity.cli", resource="catalog") as auth:
                if auth.owner_epoch != options["owner_epoch"]:
                    raise PermissionDenied("Owner epoch changed.")
                if options["manifest"]:
                    latest = ProductRevision.objects.filter(product_id=OuterRef("product_id")).order_by("-number")
                    revisions = ProductRevision.objects.filter(id=Subquery(latest.values("id")[:1]))
                    repositories = list(Repository.objects.filter(
                        productcomponent__revision__in=revisions, provider="github-inventory-v1",
                        enabled=False).exclude(repositoryretirement__state="completed").distinct().order_by("name").values("name", "external_id")[:201])
                    if len(repositories) > 200:
                        raise ConfigurationError("Catalog scope exceeds sync bounds or is empty.")
                    uncertain = set(Repository.objects.filter(repositoryretirement__state="uncertain").values_list("external_id", flat=True))
                    result = {"repositories": repositories, "owner_epoch": auth.owner_epoch,
                              "activity_repositories": [r for r in repositories if r["external_id"] not in uncertain]}
                else:
                    result = ingest(actor=state.owner, rows=rows)
        except (ConfigurationError, GovernanceConflict, PermissionDenied, OwnerState.DoesNotExist) as exc:
            raise CommandError("Invalid or unauthorized repository activity.") from exc
        self.stdout.write(canonical_json(result))
