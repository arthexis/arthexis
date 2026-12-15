"""Existing trusted owner-local collector boundary; no credential input."""
import sys
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError
from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.demand import webhook_lifecycle as lifecycle
from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict, authorize, local_operation

class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("phase", choices=("pending", "finish", *lifecycle.ACTIONS))
        parser.add_argument("--repository")
        parser.add_argument("--owner-id", type=int, required=True)
        parser.add_argument("--owner-epoch", type=int, required=True)
        parser.add_argument("--confirm-local-operator", action="store_true")

    def handle(self, *args, **opts):
        try:
            if not opts["confirm_local_operator"]:
                raise PermissionDenied
            state = OwnerState.objects.get(pk=1)
            if opts["phase"] == "pending" and opts["repository"] is None:
                auth = authorize(actor=state.owner, operation="webhook.collect", resource="catalog")
                if (auth.actor_id, auth.owner_epoch) != (opts["owner_id"], opts["owner_epoch"]):
                    raise PermissionDenied
                self.stdout.write(canonical_json(lifecycle.pending(auth.owner_epoch)))
                return
            with local_operation(actor=state.owner, operation="webhook.collect", resource="catalog") as auth:
                if (auth.actor_id, auth.owner_epoch) != (opts["owner_id"], opts["owner_epoch"]):
                    raise PermissionDenied
                phase = opts["phase"]
                if phase in lifecycle.ACTIONS:
                    result = lifecycle.request(actor=state.owner, repository=opts["repository"], action=phase)
                elif opts["repository"] is not None:
                    raise ConfigurationError("Invalid collection phase.")
                else:
                    raw = sys.stdin.read(2049)
                    if len(raw) > 2048:
                        raise ConfigurationError("Invalid observation.")
                    data = loads(raw)
                    if type(data) is not dict or set(data) != {"command_id", "code", "hook_id"}:
                        raise ConfigurationError("Invalid observation.")
                    result = lifecycle.finish(actor=state.owner, epoch=auth.owner_epoch,
                        command_id=UUID(data["command_id"]), code=data["code"], hook_id=data["hook_id"])
        except (PermissionDenied, OwnerState.DoesNotExist, GovernanceConflict, ConfigurationError, ValueError, TypeError, KeyError):
            raise CommandError("Webhook collection unavailable.") from None
        self.stdout.write(canonical_json(result))
