"""Owner-local CLI for the same bounded issue Drive operations as MCP."""
import sys
from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import PermissionDenied
from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict
from apps.demand import drive_operations


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("phase", choices=("lookup", "preview", "start"))
        parser.add_argument("--owner-id", type=int, required=True)
        parser.add_argument("--owner-epoch", type=int, required=True)
        parser.add_argument("--confirm-local-operator", action="store_true")

    def handle(self, *args, **options):
        try:
            state = OwnerState.objects.get(pk=1)
            if (not options["confirm_local_operator"] or state.owner_id != options["owner_id"]
                    or state.epoch != options["owner_epoch"]):
                raise PermissionDenied("Owner changed.")
            payload = sys.stdin.read(131073)
            if len(payload) > 131072:
                raise ConfigurationError("Input exceeds budget.")
            result = drive_operations.call(actor=state.owner,
                operation="arthexis_drive_issue_" + options["phase"], arguments=loads(payload))
        except (PermissionDenied, ConfigurationError, GovernanceConflict, OwnerState.DoesNotExist) as exc:
            raise CommandError("Issue Drive request rejected.") from exc
        self.stdout.write(canonical_json(result))
