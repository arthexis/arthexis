"""Trusted owner-local metadata refresh; no external write or web endpoint."""
import sys

from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError

from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.demand import github_work, github_hint_queue, issue_drive_source
from apps.demand.models import Repository, GitHubWebhookEnrollment
from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict, authorize, local_operation


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("phase", choices=["pending", "scope", "refresh", "hint-pending", "hint-scope", "hint-finish", "hint-enroll", "hint-disable", "drive-pending", "drive-finish"])
        parser.add_argument("--repository-id", type=int)
        parser.add_argument("--owner-id", type=int, required=True)
        parser.add_argument("--owner-epoch", type=int, required=True)
        parser.add_argument("--confirm-local-operator", action="store_true")

    def handle(self, *args, **opts):
        if not opts["confirm_local_operator"]:
            raise CommandError("Local operator confirmation required.")
        try:
            state = OwnerState.objects.get(pk=1)
            if opts["phase"] in ("pending", "hint-pending") and opts["repository_id"] is None:
                auth = authorize(actor=state.owner, operation="github.work.collect", resource="catalog")
                if (auth.actor_id, auth.owner_epoch) != (opts["owner_id"], opts["owner_epoch"]):
                    raise PermissionDenied("Owner changed.")
                result = (github_work.pending_refresh(actor=state.owner) if opts["phase"] == "pending"
                          else github_hint_queue.pending(auth.owner_epoch))
                self.stdout.write(canonical_json(result))
                return
            with local_operation(actor=state.owner, operation="github.work.collect", resource="catalog") as auth:
                if (auth.actor_id, auth.owner_epoch) != (opts["owner_id"], opts["owner_epoch"]):
                    raise PermissionDenied("Owner changed.")
                kwargs = {"actor": state.owner, "repository_id": opts["repository_id"]}
                phase = opts["phase"]
                if phase == "drive-pending":
                    result = issue_drive_source.pending(actor=state.owner)
                elif phase == "drive-finish":
                    result = issue_drive_source.finish(actor=state.owner, document=loads(sys.stdin.read(131073)))
                elif phase in ("hint-enroll", "hint-disable") and opts["repository_id"] is not None:
                    result = github_hint_queue.configure(state.owner, auth.owner_epoch, opts["repository_id"], phase == "hint-enroll")
                elif phase == "hint-scope" and opts["repository_id"] is not None:
                    result = github_hint_queue.scope(state.owner, auth.owner_epoch, opts["repository_id"])
                elif phase == "hint-finish" and opts["repository_id"] is not None:
                    payload = sys.stdin.read(131073)
                    if len(payload) > 131072:
                        raise ConfigurationError("Work snapshot exceeds input budget.")
                    result = github_hint_queue.finish(state.owner, auth.owner_epoch, opts["repository_id"], loads(payload))
                elif opts["phase"] == "scope" and opts["repository_id"] is not None:
                    result = github_work.scope(**kwargs)
                elif opts["phase"] == "refresh" and opts["repository_id"] is not None:
                    payload = sys.stdin.read(131073)
                    if len(payload) > 131072:
                        raise ConfigurationError("Work snapshot exceeds input budget.")
                    result = github_work.reconcile(**kwargs, document=loads(payload))
                else:
                    raise ConfigurationError("Invalid work phase.")
        except (ConfigurationError, GovernanceConflict, PermissionDenied,
                OwnerState.DoesNotExist, Repository.DoesNotExist, GitHubWebhookEnrollment.DoesNotExist, KeyError, TypeError, ValueError) as exc:
            raise CommandError("Work refresh rejected.") from exc
        self.stdout.write(canonical_json(result))
