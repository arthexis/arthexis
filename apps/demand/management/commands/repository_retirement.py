"""Owner-local, non-destructive retirement preflight."""
import sys

from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError

from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.demand.retirement import preview
from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict, local_operation


class Command(BaseCommand):
    help = "Preview retirement using owner-attested deployment inventory from stdin."

    def add_arguments(self, parser):
        parser.add_argument("repository_id", type=int)
        parser.add_argument("--owner-id", type=int, required=True)
        parser.add_argument("--owner-epoch", type=int, required=True)
        parser.add_argument("--confirm-local-operator", action="store_true")

    def handle(self, *args, **options):
        if not options["confirm_local_operator"]:
            raise CommandError("Local operator confirmation required.")
        try:
            inventory = loads(sys.stdin.read(128 * 1024 + 1))
            state = OwnerState.objects.get(pk=1)
            if (state.owner_id, state.epoch) != (options["owner_id"], options["owner_epoch"]):
                raise PermissionDenied("Owner changed.")
            with local_operation(actor=state.owner, operation="repository.retirement.cli",
                                 resource="catalog") as auth:
                if auth.owner_epoch != options["owner_epoch"]:
                    raise PermissionDenied("Owner epoch changed.")
                result = preview(actor=state.owner, repository_id=options["repository_id"],
                                 inventory=inventory)
        except (ConfigurationError, GovernanceConflict, PermissionDenied, OwnerState.DoesNotExist) as exc:
            raise CommandError("Invalid or unauthorized retirement preview.") from exc
        self.stdout.write(canonical_json(result))
