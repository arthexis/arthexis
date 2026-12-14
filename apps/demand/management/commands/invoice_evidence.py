"""Explicit local operator entrypoint, not a web or generic execution endpoint."""
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError

from apps.configuration.codec import ConfigurationError, canonical_json
from apps.demand.invoice_evidence import read
from apps.governance.services import GovernanceConflict


class Command(BaseCommand):
    help = "Read bounded ContaDigital invoice metadata using the installed local provider."

    def add_arguments(self, parser):
        parser.add_argument("--owner-id", type=int, required=True)
        parser.add_argument("--owner-epoch", type=int, required=True)
        parser.add_argument("--confirm-local-operator", action="store_true")
        parser.add_argument("--company-id", type=int, required=True)
        parser.add_argument("--from", dest="start", required=True)
        parser.add_argument("--to", dest="end", required=True)
        parser.add_argument("--direction", choices=("E", "R"), required=True)
        parser.add_argument("--limit", type=int, default=20)

    def handle(self, *args, **options):
        if not options["confirm_local_operator"]:
            raise CommandError("Confirmed local operator required.")
        try:
            actor = get_user_model().objects.get(pk=options["owner_id"])
            result = read(actor=actor, **{key: options[key] for key in
                          ("owner_epoch", "company_id", "start", "end", "direction", "limit")})
            self.stdout.write(canonical_json(result))
        except (ConfigurationError, GovernanceConflict, PermissionDenied, get_user_model().DoesNotExist) as exc:
            raise CommandError("Invoice evidence unavailable or unauthorized.") from exc
