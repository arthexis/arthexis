"""Portable redacted snapshots; no envelope is authority, approval or a secret."""

from datetime import datetime, timedelta
from uuid import UUID

from django.utils import timezone

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.configuration.models import Definition, Record
from apps.demand.contracts import positive
from apps.demand.models import DemandItem, Dependency, Issue, Repository, Reservation, WorkspaceEntry, WorkspacePolicy
from apps.demand.services import FRESHNESS_WINDOW
from apps.governance.models import OwnerState
from apps.governance.services import local_operation
from apps.workflows.models import Execution, WorkflowInstance

from .skills import get_skill

KINDS = ("workspace", "demand", "workflow", "repository", "record", "configuration", "execution", "issue")
TTL = timedelta(minutes=5)
PAGE = 25
_FIELDS = {
    "schema_version", "source", "source_epoch", "locator", "issued_at", "expires_at",
    "snapshot", "skill", "digest",
}


def _stamp(value):
    return value.isoformat().replace("+00:00", "Z")


def _parse_stamp(value):
    if type(value) is not str or not value.endswith("Z"):
        raise ConfigurationError("Invalid context timestamp.")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ConfigurationError("Invalid context timestamp.") from exc
    if _stamp(parsed) != value:
        raise ConfigurationError("Noncanonical context timestamp.")
    return parsed


def locator(kind, resource_id):
    if type(kind) is not str or kind not in KINDS:
        raise ConfigurationError("Unknown context kind.")
    positive(resource_id)
    if kind == "workspace" and resource_id != 1:
        raise ConfigurationError("Workspace locator must be 1.")
    return {"kind": kind, "id": resource_id}


def _get(model, resource_id, *related):
    obj = model.objects.select_related(*related).filter(pk=resource_id).first() if related else model.objects.filter(pk=resource_id).first()
    if obj is None:
        raise ConfigurationError("Context resource unavailable.")
    return obj


def _bounded(query, field):
    values = list(query.order_by(field).values_list(field, flat=True)[:PAGE + 1])
    return {"ids": values[:PAGE], "truncated": len(values) > PAGE}


def _issue_metadata(item, now):
    repo = item.repository
    return {
        "id": item.pk, "external_id": item.external_id, "repository_id": repo.pk,
        "number": item.number, "state": item.state, "conflict": item.conflict,
        "updated_at": _stamp(item.remote_updated_at), "observed_at": _stamp(item.observed_at),
        "stale": not repo.enabled or repo.status != "complete" or item.conflict
        or item.poll_generation != repo.poll_generation or item.observed_at < now - FRESHNESS_WINDOW
        or repo.observed_at is None or repo.observed_at < now - FRESHNESS_WINDOW,
    }


def _snapshot(ref, now):
    """Allowlist only structural metadata; never serialize ORM records wholesale."""
    kind, pk = ref["kind"], ref["id"]
    if kind == "workspace":
        policy = WorkspacePolicy.objects.filter(pk=1).first()
        return {
            "version": policy.version if policy else 1, "limit": policy.limit if policy else 3,
            "reserved": Reservation.objects.filter(released_at__isnull=True).count(),
            "demand": _bounded(DemandItem.objects.all(), "pk"),
            "repositories": _bounded(Repository.objects.all(), "pk"),
        }
    if kind == "demand":
        item = _get(DemandItem, pk, "record")
        entry = WorkspaceEntry.objects.filter(demand=item).select_related("workflow").first()
        reservation = Reservation.objects.filter(demand=item, released_at__isnull=True).first()
        links = list(Issue.objects.filter(issuelink__demand=item).select_related("repository").order_by("pk")[:PAGE + 1])
        return {
            "kind": item.kind, "record_id": item.record_id, "record_version": item.record.version,
            "workflow_id": entry.workflow_id if entry else None,
            "workflow_version": entry.workflow.version if entry else None,
            "workflow_status": entry.workflow.status if entry else "unselected",
            "reservation_id": reservation.pk if reservation else None,
            "prerequisites": _bounded(Dependency.objects.filter(demand=item, active=True), "prerequisite_id"),
            "issues": {"items": [_issue_metadata(issue, now) for issue in links[:PAGE]],
                       "truncated": len(links) > PAGE},
        }
    if kind == "record":
        item = _get(Record, pk)
        return {"version": item.version, "revision_id": item.revision_id, "definition_id": item.definition_id}
    if kind == "configuration":
        item = _get(Definition, pk)
        return {"version": item.version, "latest_revision": item.latest_revision}
    if kind == "workflow":
        item = _get(WorkflowInstance, pk, "subject", "revision")
        if item.revision.graph.get("schema_version") == 2:
            from apps.workflows.live import projection

            _, groups = projection(item)
            # Include an exact digest even when the bounded list is truncated.
            tokens = [{"id": token["instance"], "version": token["version"], "status": token["status"]}
                      for group in groups for token in group["tokens"]]
            advanced = {"token_digest": digest(groups), "tokens": tokens[:PAGE], "truncated": len(tokens) > PAGE}
        else:
            advanced = None
        executions = list(Execution.objects.filter(intent__instance=item).order_by("pk").values("pk", "version", "state")[:PAGE + 1])
        return {
            "version": item.version, "revision_id": item.revision_id,
            "subject_id": item.subject_id, "subject_version": item.subject.version,
            "status": item.status,
            **({"advanced": advanced} if advanced is not None else {}),
            "executions": {"items": executions[:PAGE], "truncated": len(executions) > PAGE},
        }
    if kind == "repository":
        item = _get(Repository, pk)
        # Disabled scope is historical only; no issue metadata exported.
        return {
            "version": item.version, "external_id": item.external_id,
            "enabled": item.enabled, "status": item.status, "generation": item.poll_generation,
            "observed_at": _stamp(item.observed_at) if item.observed_at else None,
            "stale": not item.enabled or item.status != "complete"
            or item.observed_at is None or item.observed_at < now - FRESHNESS_WINDOW,
        }
    if kind == "issue":
        return _issue_metadata(_get(Issue, pk, "repository"), now)
    if kind == "execution":
        item = _get(Execution, pk, "intent")
        return {"version": item.version, "state": item.state,
                "workflow_id": item.intent.instance_id,
                "workflow_version": item.intent.workflow_version}
    raise ConfigurationError("Unknown context kind.")


def _skill_pin():
    skill = get_skill("workspace-context", 1)
    return {key: skill[key] for key in ("id", "version", "digest")}


def export_context(*, actor, kind, resource_id):
    ref = locator(kind, resource_id)
    with local_operation(actor=actor, operation="context.export", resource=f"{kind}:{resource_id}"):
        now = timezone.now()
        source = OwnerState.objects.get(pk=1)
        payload = {
            "schema_version": 1, "source": str(source.context_namespace), "source_epoch": source.epoch,
            "locator": ref, "issued_at": _stamp(now), "expires_at": _stamp(now + TTL),
            "snapshot": _snapshot(ref, now), "skill": _skill_pin(),
        }
        return {**payload, "digest": digest(payload)}


def _validate(envelope):
    canonical_json(envelope)
    if type(envelope) is not dict or envelope.keys() != _FIELDS:
        raise ConfigurationError("Invalid context envelope.")
    if type(envelope["schema_version"]) is not int or envelope["schema_version"] != 1:
        raise ConfigurationError("Unsupported context schema.")
    positive(envelope["source_epoch"])
    ref = envelope["locator"]
    if type(ref) is not dict or ref.keys() != {"kind", "id"}:
        raise ConfigurationError("Invalid context locator.")
    locator(ref["kind"], ref["id"])
    try:
        source = UUID(envelope["source"])
        if str(source) != envelope["source"]:
            raise ValueError
    except (ValueError, TypeError, AttributeError) as exc:
        raise ConfigurationError("Invalid context source.") from exc
    issued, expires = _parse_stamp(envelope["issued_at"]), _parse_stamp(envelope["expires_at"])
    if expires - issued != TTL:
        raise ConfigurationError("Invalid context freshness interval.")
    pin = envelope["skill"]
    if type(pin) is not dict or pin.keys() != {"id", "version", "digest"}:
        raise ConfigurationError("Invalid skill pin.")
    skill = get_skill(pin["id"], pin["version"])
    if pin["digest"] != skill["digest"] or pin != _skill_pin():
        raise ConfigurationError("Unsupported skill pin.")
    if type(envelope["snapshot"]) is not dict or envelope["digest"] != digest(
        {key: value for key, value in envelope.items() if key != "digest"}
    ):
        raise ConfigurationError("Invalid context digest.")
    return ref, issued, expires


def check_context(*, actor, envelope):
    """Check a locator against live admitted state; never trust supplied content."""
    with local_operation(actor=actor, operation="context.check", resource="context"):
        ref, issued, expires = _validate(envelope)
        now = timezone.now()
        source = OwnerState.objects.get(pk=1)
        if envelope["source"] != str(source.context_namespace):
            return {"status": "foreign"}
        if issued > now or expires <= now:
            return {"status": "expired"}
        if envelope["source_epoch"] != source.epoch:
            return {"status": "stale"}
        try:
            snapshot = _snapshot(ref, now)
        except ConfigurationError:
            return {"status": "unavailable"}
        # An unsigned checksum detects corruption, not sender identity. Never
        # echo the caller's snapshot or derive permissions from it.
        return {"status": "current" if digest(snapshot) == digest(envelope["snapshot"]) else "stale"}
