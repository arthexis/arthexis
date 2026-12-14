"""Owner-confirmed empty-scope retirement through the existing local collector."""
import re
from uuid import uuid4

from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, local_operation
from .github_work import require_current
from .models import Repository, RepositoryRetirement
from .retirement import _plan
from .retirement_execution import _finish, _local_plan


def inventory():
    return {"captured_at": timezone.now().isoformat(), "nodes": []}


def plan(repository):
    result = _local_plan(_plan(repository, inventory()))
    try:
        cache = require_current(repository)
        if cache.selected_issues or cache.selected_pulls:
            raise ConfigurationError("Retirement requires the complete open work set without unrelated selection.")
    except ConfigurationError:
        result["blockers"] = sorted(set(result["blockers"] + ["fresh GitHub work refresh required"]))
        result["eligible"] = False
    return {**result, "digest": digest(result)}


def request(*, actor, repository_id, expected_digest, confirmation, refresh_id=None):
    with local_operation(actor=actor, operation="repository.retirement.queue",
                         resource=f"repository:{repository_id}") as auth:
        repo = Repository.objects.get(pk=repository_id)
        if refresh_id is not None:
            require_current(repo, refresh_id=refresh_id)
        reviewed = plan(repo)
        if not re.fullmatch(r"arthexis/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", repo.name):
            raise ConfigurationError("Repository outside collector scope.")
        if (reviewed["digest"] != expected_digest or confirmation != repo.name
                or not reviewed["eligible"] or reviewed["tracked_nodes"]):
            raise GovernanceConflict("Retirement scope or confirmation changed.")
        if RepositoryRetirement.objects.filter(repository=repo).exists():
            raise GovernanceConflict("Retirement already requested.")
        reviewed.pop("digest")
        return RepositoryRetirement.objects.create(
            command_id=uuid4(), repository=repo, plan=reviewed, digest=digest(reviewed),
            state="queued", actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)


def pending(*, actor):
    with local_operation(actor=actor, operation="repository.retirement.pending",
                         resource="catalog") as auth:
        return [{"command_id": str(row.command_id), "state": row.state,
                 "id": row.repository.external_id, "name": row.repository.name}
                for row in RepositoryRetirement.objects.filter(
                    actor_id=auth.actor_id, owner_epoch=auth.owner_epoch,
                    state__in=("queued", "uncertain")).select_related("repository").order_by("pk")[:20]]


def claim(*, actor, command_id):
    """Commit uncertainty before any external deletion; claim exactly once."""
    with local_operation(actor=actor, operation="repository.retirement.claim",
                         resource=f"retirement:{command_id}") as auth:
        row = RepositoryRetirement.objects.select_related("repository").get(command_id=command_id)
        if (row.actor_id != auth.actor_id or row.owner_epoch != auth.owner_epoch
                or row.state != "queued"):
            raise GovernanceConflict("Retirement not claimable.")
        cache = require_current(row.repository, row.plan.get("work_digest"))
        if cache.captured_at < row.created_at:
            raise GovernanceConflict("Refresh GitHub work after confirmation before claim.")
        reviewed = plan(row.repository)
        if (reviewed["digest"] != row.digest or not reviewed["eligible"]
                or reviewed["tracked_nodes"]):
            raise GovernanceConflict("Retirement plan changed.")
        row.state = "uncertain"
        row.save(update_fields=("state",))
        return {"command_id": str(row.command_id), "name": row.repository.name,
                "id": row.repository.external_id, "digest": row.digest}


def complete(*, actor, command_id, receipt):
    with local_operation(actor=actor, operation="repository.retirement.collector",
                         resource=f"retirement:{command_id}") as auth:
        row = RepositoryRetirement.objects.get(command_id=command_id)
        if (row.actor_id != auth.actor_id or row.owner_epoch != auth.owner_epoch
                or row.state not in ("uncertain", "completed")):
            raise GovernanceConflict("Retirement not reconcilable.")
        if (type(receipt) is not dict or receipt.get("command_id") != str(command_id)
                or receipt.get("digest") != row.digest or receipt.get("status") != 204
                or receipt.get("verified_absent") is not True):
            raise ConfigurationError("Verified collector receipt required.")
        result = _finish(actor=actor, command_id=command_id, inventory=inventory(),
                         receipt={"name": receipt.get("name"), "id": receipt.get("id"),
                                  "deleted": True})
        if result.receipt != receipt:
            if result.receipt.get("status") == 204:
                raise GovernanceConflict("Retirement receipt changed.")
            result.receipt = receipt
            result.save(update_fields=("receipt",))
        return {"command_id": str(result.command_id), "state": result.state}
