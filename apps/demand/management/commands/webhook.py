"""Owner-local CLI for the same lifecycle service used by MCP."""
from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError
from apps.configuration.codec import ConfigurationError, canonical_json
from apps.demand import webhook_lifecycle
from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict

class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("action", choices=webhook_lifecycle.ACTIONS)
        parser.add_argument("repository")

    def handle(self, *args, **opts):
        try:
            state = OwnerState.objects.get(pk=1)
            result = webhook_lifecycle.request(actor=state.owner, repository=opts["repository"], action=opts["action"])
        except (OwnerState.DoesNotExist, PermissionDenied, ConfigurationError, GovernanceConflict):
            raise CommandError("Webhook operation unavailable.") from None
        self.stdout.write(canonical_json(result))
