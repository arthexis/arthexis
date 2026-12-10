"""Local-only initial owner selection and independent recovery."""

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError

from apps.governance.services import (
    GovernanceConflict,
    bootstrap_owner,
    recover_owner_locally,
)


class Command(BaseCommand):
    help = "Select or recover the primary owner as an authorized local operator."

    def add_arguments(self, parser):
        parser.add_argument("owner_id", type=int)
        parser.add_argument("--recover-epoch", type=int)
        parser.add_argument("--confirm-local-operator", action="store_true")

    def handle(self, *args, **options):
        if not options["confirm_local_operator"]:
            raise CommandError("Explicit local operator confirmation required.")
        try:
            if options["recover_epoch"] is None:
                actor = get_user_model().objects.get(pk=options["owner_id"])
                state = bootstrap_owner(actor=actor)
            else:
                state = recover_owner_locally(
                    owner_id=options["owner_id"],
                    expected_epoch=options["recover_epoch"],
                )
        except (PermissionDenied, GovernanceConflict, get_user_model().DoesNotExist) as exc:
            raise CommandError("Owner selection or recovery denied.") from exc
        self.stdout.write(f"Owner {state.owner_id}; epoch {state.epoch}.")
