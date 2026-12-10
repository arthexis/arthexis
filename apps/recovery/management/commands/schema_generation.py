"""Local schema-generation rehearsal; never switches authority."""

from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.governance.services import GovernanceConflict
from apps.recovery.generation import apply_locally
from arthexis.reconciliation.generation import inspect


class Command(BaseCommand):
    help = "Inspect or rehearse an explicit schema-generation mapping."

    def add_arguments(self, parser):
        parser.add_argument("operation", choices=("plan", "apply", "export-native"))
        parser.add_argument("--source", required=True)
        parser.add_argument("--source-sha256", required=True)
        parser.add_argument("--plan-digest")
        parser.add_argument("--destination")
        parser.add_argument("--owner-id", type=int)
        parser.add_argument("--confirm-local-operator", action="store_true")
        parser.add_argument("--confirm-disposable-clone", action="store_true")

    def handle(self, *args, **options):
        if not options["confirm_local_operator"]:
            raise CommandError("Explicit local operator confirmation required.")
        try:
            if options["operation"] == "export-native":
                from arthexis.reconciliation.native_export import export_native

                if not options["destination"]:
                    raise ConfigurationError("New normalized capture path required.")
                result = export_native(options["source"], options["source_sha256"], options["destination"],
                                       confirm_disposable_fixture=options["confirm_disposable_clone"])
            elif options["operation"] == "plan":
                report, _, _ = inspect(options["source"], options["source_sha256"])
                result = {**report, "plan_digest": digest(report), "dry_run": True}
            else:
                row = apply_locally(owner_id=options["owner_id"], source=options["source"],
                                    expected_sha256=options["source_sha256"],
                                    expected_plan_digest=options["plan_digest"],
                                    confirm_disposable_clone=options["confirm_disposable_clone"])
                result = {**row.report, "plan_digest": row.plan_digest, "receipt_id": row.pk, "dry_run": False}
        except (ConfigurationError, GovernanceConflict, PermissionDenied, OSError) as exc:
            raise CommandError("Generation mapping rejected; source and target authority unchanged.") from exc
        self.stdout.write(canonical_json(result))
