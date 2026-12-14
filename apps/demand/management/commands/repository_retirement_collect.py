"""Trusted local collector boundary; not exposed by the web or MCP."""
import sys
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import PermissionDenied

from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.demand import retirement_queue as queue
from apps.demand.models import RepositoryRetirement
from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict, local_operation


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("phase", choices=["pending", "claim", "complete"])
        parser.add_argument("--command-id", type=UUID)
        parser.add_argument("--owner-id", type=int, required=True)
        parser.add_argument("--owner-epoch", type=int, required=True)
        parser.add_argument("--confirm-local-operator", action="store_true")

    def handle(self, *args, **opts):
        if not opts["confirm_local_operator"]:
            raise CommandError("Local operator confirmation required.")
        try:
            state = OwnerState.objects.get(pk=1)
            with local_operation(actor=state.owner, operation="repository.retirement.collect",
                                 resource="catalog") as auth:
                if (auth.actor_id, auth.owner_epoch) != (opts["owner_id"], opts["owner_epoch"]):
                    raise PermissionDenied("Owner changed.")
                command = opts["command_id"]
                if opts["phase"] == "pending" and command is None:
                    result = queue.pending(actor=state.owner)
                elif opts["phase"] == "claim" and command:
                    result = queue.claim(actor=state.owner, command_id=command)
                elif opts["phase"] == "complete" and command:
                    result = queue.complete(actor=state.owner, command_id=command,
                        receipt=loads(sys.stdin.read(8193)))
                else:
                    raise ConfigurationError("Invalid collector phase.")
        except (ConfigurationError, GovernanceConflict, PermissionDenied,
                OwnerState.DoesNotExist, RepositoryRetirement.DoesNotExist) as exc:
            raise CommandError("Retirement collector request rejected.") from exc
        self.stdout.write(canonical_json(result))
