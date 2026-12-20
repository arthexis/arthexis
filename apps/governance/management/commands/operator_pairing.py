"""Trusted local enrollment/revocation; never distributed as an MCP command."""
from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import PermissionDenied

from apps.governance import operator_sessions as operators
from apps.governance.services import GovernanceConflict


class Command(BaseCommand):
    help = "Enroll or revoke the INTERCAL browser pairing against an existing GWay association."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=("enroll", "revoke", "rename-human"))
        parser.add_argument("--expected-epoch", type=int, required=True)
        parser.add_argument("--account-id", type=int)
        parser.add_argument("--expected-version", type=int)
        parser.add_argument("--binding-id", type=int)
        parser.add_argument("--expected-username")
        parser.add_argument("--recovery-verified", action="store_true")
        parser.add_argument("--confirm", action="store_true")

    def handle(self, *args, **options):
        if not options["confirm"]:
            raise CommandError("Explicit local confirmation required.")
        try:
            if options["action"] == "enroll":
                if options["account_id"] is None or options["expected_version"] is None:
                    raise CommandError("Account ID and expected version required.")
                binding = operators.enroll(account_id=options["account_id"],
                    expected_epoch=options["expected_epoch"], expected_version=options["expected_version"])
                self.stdout.write(f"INTERCAL enrolled; binding={binding.pk}")
            elif options["action"] == "rename-human":
                if not options["recovery_verified"] or not options["expected_username"]:
                    raise CommandError("Verify email recovery and reconcile deployment provisioning first.")
                from arthexis.password_recovery import delivery_ready

                if not delivery_ready():
                    raise CommandError("Recovery delivery is unavailable.")
                owner = operators.rename_human_owner(expected_epoch=options["expected_epoch"],
                                                      expected_username=options["expected_username"])
                self.stdout.write(f"Human owner renamed; owner ID={owner.pk}; legacy admin reserved.")
            else:
                if options["binding_id"] is None:
                    raise CommandError("Binding ID required.")
                operators.revoke(binding_id=options["binding_id"], expected_epoch=options["expected_epoch"])
                self.stdout.write("INTERCAL revoked.")
        except (PermissionDenied, GovernanceConflict) as exc:
            raise CommandError("Operator association unavailable or changed.") from exc
