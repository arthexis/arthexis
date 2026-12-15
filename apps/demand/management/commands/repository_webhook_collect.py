"""Trusted collector only; provisioning input is private stdin, never MCP."""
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
        parser.add_argument("phase", choices=("pending", "claim", "check", "provision", "finish", "awaiting-deliveries", "delivery", *lifecycle.ACTIONS))
        parser.add_argument("--repository")
        parser.add_argument("--owner-id", type=int, required=True)
        parser.add_argument("--owner-epoch", type=int, required=True)
        parser.add_argument("--confirm-local-operator", action="store_true")

    def handle(self, *args, **opts):
        try:
            if not opts["confirm_local_operator"]:
                raise PermissionDenied
            state = OwnerState.objects.get(pk=1)
            if opts["phase"] in ("pending", "awaiting-deliveries") and opts["repository"] is None:
                auth = authorize(actor=state.owner, operation="webhook.collect", resource="catalog")
                if (auth.actor_id, auth.owner_epoch) != (opts["owner_id"], opts["owner_epoch"]):
                    raise PermissionDenied
                self.stdout.write(canonical_json(lifecycle.pending(auth.owner_epoch) if opts["phase"] == "pending" else lifecycle.awaiting_deliveries(auth.owner_epoch)))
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
                    budget = 8192 if phase == "delivery" else 2048
                    raw = sys.stdin.read(budget+1)
                    if len(raw) > budget:
                        raise ConfigurationError("Invalid observation.")
                    data = loads(raw)
                    if type(data) is not dict:
                        raise ConfigurationError("Invalid observation.")
                    if phase == "delivery":
                        if set(data) != {"command_id", "hook_id", "deliveries"}:
                            raise ConfigurationError("Invalid delivery observation.")
                        result = lifecycle.accept_delivery(auth.owner_epoch, UUID(data["command_id"]),
                            data["hook_id"], data["deliveries"])
                        self.stdout.write(canonical_json(result))
                        return
                    if phase == "provision":
                        if set(data) != {"command_id", "material"}:
                            raise ConfigurationError("Invalid provisioning request.")
                        row = lifecycle.current(auth.owner_epoch, UUID(data["command_id"]))
                        if row.action != "enable" or row.code != "write_claimed" or lifecycle.managed_hook(row) is not None:
                            raise ConfigurationError("Provisioning unavailable.")
                        from apps.demand import webhook_key_install
                        result = webhook_key_install.install(
                            repository_id=row.external_id, name=row.repository_name,
                            epoch=auth.owner_epoch, generation=str(row.command_id),
                            expected_generation=None, material=data["material"])
                        from apps.demand.github_hint_queue import configure
                        configure(state.owner, auth.owner_epoch, row.external_id, True)
                        self.stdout.write(canonical_json(result))
                        return
                    if phase in ("claim", "check"):
                        if set(data) != {"command_id"}:
                            raise ConfigurationError("Invalid claim.")
                        ident = UUID(data["command_id"])
                        result = (lifecycle.claim(auth.owner_epoch, ident) if phase == "claim"
                                  else lifecycle.job(lifecycle.current(auth.owner_epoch, ident)))
                        self.stdout.write(canonical_json(result))
                        return
                    if set(data) != {"command_id", "code", "hook_id"}:
                        raise ConfigurationError("Invalid observation.")
                    result = lifecycle.finish(actor=state.owner, epoch=auth.owner_epoch,
                        command_id=UUID(data["command_id"]), code=data["code"], hook_id=data["hook_id"])
        except (PermissionDenied, OwnerState.DoesNotExist, GovernanceConflict, ConfigurationError, ValueError, TypeError, KeyError):
            raise CommandError("Webhook collection unavailable.") from None
        self.stdout.write(canonical_json(result))
