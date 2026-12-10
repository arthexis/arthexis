"""Independent, local-only configuration operator commands."""

import os
from pathlib import Path

from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError

from apps.configuration.codec import ConfigurationError, MAX_BYTES, canonical_json
from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict
from apps.recovery import services
from apps.recovery.restore import restore_locally


class Command(BaseCommand):
    help = "Inspect or recover accepted configuration without GitHub, AI or a broker."

    def add_arguments(self, parser):
        parser.add_argument("operation", choices=("diagnostics", "bootstrap", "export", "pause", "rollback", "restore"))
        parser.add_argument("--owner-id", type=int)
        parser.add_argument("--expected-version", type=int)
        parser.add_argument("--release-id", type=int)
        parser.add_argument("--expected-digest")
        parser.add_argument("--file")
        parser.add_argument("--confirm-local-operator", action="store_true")
        parser.add_argument("--confirm-disposable-clone", action="store_true")

    def handle(self, *args, **options):
        operation = options["operation"]
        if not options["confirm_local_operator"]:
            raise CommandError("Explicit local operator confirmation required.")
        owner_id = options["owner_id"]
        try:
            if operation == "diagnostics":
                result = services.diagnostics_locally()
            elif operation == "bootstrap":
                row = services.bootstrap_locally(owner_id=owner_id)
                result = {"release": row.sequence, "digest": row.digest, "dispatch": False}
            elif operation == "pause":
                row = services.pause_locally(owner_id=owner_id, expected_version=options["expected_version"])
                result = {"version": row.version, "dispatch": False}
            elif operation == "rollback":
                row = services.rollback_locally(owner_id=owner_id, expected_version=options["expected_version"],
                                                release_id=options["release_id"], expected_digest=options["expected_digest"])
                result = {"release": row.sequence, "digest": row.digest, "dispatch": False}
            elif operation == "export":
                from apps.governance.services import _owner

                state = OwnerState.objects.get(pk=1)
                if state.owner_id != owner_id or not options["file"]:
                    raise ConfigurationError("Selected owner and new output path required.")
                owner = _owner(state, state.owner)
                archive = services.export_locally(owner_id=owner.pk)
                content = canonical_json(archive).encode("utf-8")
                # Never overwrite a previous backup or follow its final symlink.
                fd = os.open(options["file"], os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
                result = {"digest": archive["digest"], "bytes": len(content)}
            else:
                if not options["file"] or not options["expected_digest"]:
                    raise ConfigurationError("Backup path and independently verified digest required.")
                with Path(options["file"]).open("rb") as stream:
                    content = stream.read(MAX_BYTES + 1)
                if len(content) > MAX_BYTES:
                    raise ConfigurationError("Backup exceeds size budget.")
                row = restore_locally(owner_id=owner_id, document=content.decode("utf-8"),
                                      expected_digest=options["expected_digest"],
                                      confirm_disposable_clone=options["confirm_disposable_clone"])
                result = {"release": row.sequence, "digest": row.digest, "dispatch": False}
        except (ConfigurationError, GovernanceConflict, PermissionDenied, OSError, UnicodeError,
                OwnerState.DoesNotExist) as exc:
            raise CommandError("Recovery operation rejected; verify local state and exact inputs.") from exc
        self.stdout.write(canonical_json(result))
