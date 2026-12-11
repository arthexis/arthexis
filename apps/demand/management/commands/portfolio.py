"""Local administrative CLI for advisory portfolio reads, never approval or execution."""

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError

from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.demand import product_approval, product_operations
from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict, local_operation


class Command(BaseCommand):
    help = "Read a bounded portfolio result as the confirmed local owner. Writes are unavailable."

    def add_arguments(self, parser):
        parser.add_argument("operation")
        parser.add_argument("--arguments", default="{}")
        parser.add_argument("--owner-id", type=int, required=True)
        parser.add_argument("--owner-epoch", type=int, required=True)
        parser.add_argument("--confirm-local-operator", action="store_true")

    def handle(self, *args, **options):
        allowed = {op.name for op in (product_operations.PORTFOLIO_OPERATIONS
                   + product_operations.CENSUS_OPERATIONS + product_operations.SCOPE_OPERATIONS)
                   if not op.write}
        operation = options["operation"]
        if not options["confirm_local_operator"] or operation not in allowed:
            raise CommandError("Confirmed local operator and listed portfolio read required.")
        try:
            actor = get_user_model().objects.get(pk=options["owner_id"])
            arguments = loads(options["arguments"])
            with local_operation(actor=actor, operation="portfolio.cli.read", resource="portfolio") as auth:
                if auth.owner_epoch != options["owner_epoch"] or OwnerState.objects.get(pk=1).owner_id != actor.pk:
                    raise PermissionDenied("Exact current owner epoch required.")
                result = product_approval.execute(actor=actor, operation=operation, arguments=arguments)
                output = canonical_json(result)
        except (ConfigurationError, GovernanceConflict, PermissionDenied, get_user_model().DoesNotExist) as exc:
            raise CommandError("Invalid or unauthorized portfolio read.") from exc
        self.stdout.write(output)
