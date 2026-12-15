"""Prepare and revalidate exact procedural approval for controlled fixture dispatch."""

from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.demand.change_fixtures import _stamp
from apps.demand.changes import _evidence, _package
from apps.demand.models import Issue, PackagePull, Reservation, WorkspaceEntry
from apps.demand.services import FRESHNESS_WINDOW
from apps.demand.workspace import _blockers, _stale
from apps.governance.services import local_operation

from .dispatch_contract import ACTIONS, AGENTOPS_PROVIDER, destination_policy, require_automatic_mode
from .definitions import WorkflowConflict, positive
from .models import WorkflowInstance


def _inputs(instance, action, package_id, issue_id, pull_id, frozen_utc, destination, auth, *, execution_mode=None, legacy=False):
    if type(action) is not str or action not in ACTIONS:
        raise ConfigurationError("Controlled fixture action unavailable.")
    provider = ACTIONS[action]
    destination_policy(provider, destination)
    if provider == AGENTOPS_PROVIDER and not legacy:
        require_automatic_mode(execution_mode)
    elif execution_mode is not None:
        raise ConfigurationError("Unexpected execution mode.")
    for value in (package_id, issue_id, pull_id):
        positive(value)
    frozen = _stamp(frozen_utc)
    now = timezone.now()
    if frozen > now or frozen < now - FRESHNESS_WINDOW:
        raise WorkflowConflict("Frozen dispatch timestamp outside freshness window.")
    package = _package(package_id)
    item = package.demand
    if (instance.subject_id != item.record_id or instance.status != "active"
            or instance.revision.graph["steps"][instance.step]["kind"] != "wait"
            or not WorkspaceEntry.objects.filter(demand=item, workflow=instance).exists()
            or _blockers(item, instance)):
        raise WorkflowConflict("Selected request workflow is not ready.")
    reservation = Reservation.objects.filter(demand=item, released_at__isnull=True).first()
    if reservation is None:
        raise WorkflowConflict("Active procedural reservation required.")
    evidence, reasons, _ = _evidence(package)
    review = package.decisions.order_by("-sequence").first()
    if (reasons or review is None or review.kind != "reviewed"
            or review.sequence != package.version or review.actor_id != auth.actor_id
            or review.owner_epoch != auth.owner_epoch or review.evidence_digest != digest(evidence)):
        raise WorkflowConflict("Current reviewed package required.")
    issue = Issue.objects.select_related("repository").filter(pk=issue_id, issuelink__demand=item).first()
    link = PackagePull.objects.select_related("pull__latest", "pull__repository").filter(
        line__package=package, pull_id=pull_id,
    ).first()
    if issue is None or link is None or issue.state != "open" or _stale(issue, now - FRESHNESS_WINDOW):
        raise WorkflowConflict("Fresh scoped open issue and linked PR required.")
    issue_payload = {
        "id": issue.external_id, "repository_id": issue.repository.external_id,
        "number": issue.number, "title": issue.title, "state": issue.state,
        "updated_at": issue.remote_updated_at.isoformat().replace("+00:00", "Z"),
    }
    if digest(issue_payload) != issue.payload_digest:
        raise WorkflowConflict("Stored issue projection differs from its evidence.")
    pull = link.pull
    if pull.repository_id != issue.repository_id or pull.latest is None:
        raise WorkflowConflict("Issue and pull repository identity must agree.")
    p = pull.latest.payload
    if p["state"] != "open":
        raise WorkflowConflict("Controlled dispatch requires an open linked pull.")
    return {
        "package_id": package.pk, "issue_id": issue.pk, "pull_id": pull.pk,
        "repository_id": issue.repository.external_id, "external_issue_id": issue.external_id,
        "issue_number": issue.number, "external_pull_id": pull.external_id,
        "head": p["head"], "base": p["base"], "frozen_utc": frozen_utc,
        "destination": destination,
        **({"execution_mode": execution_mode} if provider == AGENTOPS_PROVIDER and not legacy else {}),
        "evidence_digest": digest({
            "review": review.pk, "package_version": package.version,
            "package_evidence": review.evidence_digest, "issue": issue.payload_digest,
            "issue_repository": issue.repository_id, "reservation": reservation.pk,
            "workflow": instance.pk, "occurrence": instance.version,
            "owner_epoch": auth.owner_epoch,
        }),
    }


def prepare(*, actor, instance_id, action, package_id, issue_id, pull_id, frozen_utc, destination, execution_mode=None):
    """Prepare typed inputs; execution preview/queue remain explicit owner steps."""
    positive(instance_id)
    with local_operation(actor=actor, operation="dispatch.prepare", resource=f"workflow-instance:{instance_id}") as auth:
        instance = WorkflowInstance.objects.filter(pk=instance_id).first()
        if instance is None:
            raise WorkflowConflict("Workflow unavailable.")
        return _inputs(instance, action, package_id, issue_id, pull_id, frozen_utc, destination, auth,
                       execution_mode=execution_mode)


def verify_inputs(instance, action, inputs, auth, *, version):
    expected = _inputs(instance, action, inputs["package_id"], inputs["issue_id"],
                       inputs["pull_id"], inputs["frozen_utc"], inputs["destination"], auth,
                       execution_mode=inputs.get("execution_mode"), legacy=version == 1)
    if digest(expected) != digest(inputs):
        raise WorkflowConflict("Frozen dispatch evidence changed.")
