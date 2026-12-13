"""Import local owner-attested repository deployment without provider credentials."""
import sys

from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import PermissionDenied
from apps.configuration.codec import loads, canonical_json, ConfigurationError
from apps.governance.models import OwnerState
from apps.governance.services import local_operation, GovernanceConflict
from apps.demand.repository_deployment import ingest


class Command(BaseCommand):
    help = "Import bounded terminal GWay deployment receipts from stdin as the confirmed local owner."

    def add_arguments(self, parser):
        parser.add_argument("--owner-id", type=int, required=True)
        parser.add_argument("--owner-epoch", type=int, required=True)
        parser.add_argument("--confirm-local-operator", action="store_true")

    def handle(self, *args, **options):
        if not options["confirm_local_operator"]:
            raise CommandError("Local operator confirmation required.")
        try:
            rows = loads(sys.stdin.read(128 * 1024 + 1))
            state = OwnerState.objects.get(pk=1)
            if (state.owner_id, state.epoch) != (options["owner_id"], options["owner_epoch"]):
                raise PermissionDenied("Owner epoch changed.")
            with local_operation(actor=state.owner, operation="repository.deployment.cli", resource="catalog") as auth:
                if auth.owner_epoch != options["owner_epoch"]:
                    raise PermissionDenied("Owner epoch changed.")
                result = ingest(actor=state.owner, rows=rows)
        except (ConfigurationError, GovernanceConflict, PermissionDenied, OwnerState.DoesNotExist) as exc:
            raise CommandError("Invalid or unauthorized repository deployment.") from exc
        self.stdout.write(canonical_json(result))
