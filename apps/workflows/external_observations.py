"""Bounded owner-attested evidence, with no provider client or execution authority."""

import hashlib
import json
import math
import re
from datetime import datetime, timedelta, timezone as utc_timezone

from django.utils import timezone

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.demand.models import Repository
from apps.governance.services import local_operation

from .definitions import WorkflowConflict, positive
from .models import ExecutionObservation, ExternalExecution, Transition

PROVENANCE = "owner-attested-agentops-v1"
AUTHENTICATED_PROVENANCE = "gateway-owned-agentops-v1"
COLLECTOR_PROVENANCE = "collector-owned-agentops-v1"
AUTHENTICATED_PROVENANCES = frozenset({AUTHENTICATED_PROVENANCE, COLLECTOR_PROVENANCE})
PROVIDER = "gway-agentops"
MAX_BINDINGS = 16
MAX_OBSERVATIONS = 256
HISTORY_LIMIT = 8
FRESHNESS = timedelta(minutes=5)
STATES = frozenset({"queued", "waiting_resources", "running", "uncertain", "succeeded", "failed", "cancelled"})
TERMINAL = frozenset({"succeeded", "failed", "cancelled"})
AVAILABILITY = frozenset({"observed", "unreachable", "unknown", "conflicting"})
REASONS = frozenset({"", "compute_exit_nonzero", "deadline_exceeded", "worker_launch_retry_limit",
                     "cancelled", "resource_pressure", "resource_load", "resource_memory",
                     "resource_disk", "resource_state_disk", "resource_iowait", "unknown"})
DIAGNOSTICS = frozenset({"", "bigdecimal-declaration-conflict", "unknown",
                         "compiler-error", "linker-error", "test-failure", "dependency-unavailable",
                         "configuration-invalid", "resource-exhaustion", "timeout",
                         "permission-denied", "network-failure", "cancelled"})
METRICS = {"launch_attempts": (0, 100), "worker_cpu_percent": (1, 10000),
           "worker_memory_bytes": (1, 2**53 - 1), "deadline_seconds": (1, 86400),
           "bytes_done": (0, 2**53 - 1), "files_done": (0, 2**53 - 1)}
HEX = re.compile(r"[0-9a-f]{64}")
NODE = re.compile(r"[a-z0-9][a-z0-9-]{0,79}")
TASK = re.compile(r"[0-9a-f]{32}")


def _require(ok):
    if not ok:
        raise ConfigurationError("Invalid or conflicting external observation.")


def _stamp(value):
    _require(type(value) is str and value.endswith("Z") and len(value) <= 32)
    try:
        result = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ConfigurationError("Invalid observation timestamp.") from exc
    _require(result.isoformat().replace("+00:00", "Z") == value)
    return result


def validate(document, *, now=None):
    """Closed scalar schema; no raw logs, paths, credentials, or arbitrary text."""
    _require(len(canonical_json(document)) <= 4096)
    _require(type(document) is dict)
    _require(document.keys() - {"retry_of", "source_request_id"} == {
        "schema_version", "provenance", "provider", "node", "task_id",
        "repository_id", "repository", "captured_at", "source_time", "availability",
        "state", "stage", "reason", "diagnostic", "receipt_sha256", "exit_code",
        "cleanup_verified", "metrics",
    })
    _require(type(document["schema_version"]) is int and document["schema_version"] == 1
             and type(document["provenance"]) is str
             and document["provenance"] in ({PROVENANCE} | AUTHENTICATED_PROVENANCES)
             and document["provider"] == PROVIDER)
    if document["provenance"] in AUTHENTICATED_PROVENANCES:
        _require(type(document.get("source_request_id")) is str
                 and TASK.fullmatch(document["source_request_id"]))
    else:
        _require("source_request_id" not in document)
    _require(type(document["node"]) is str and NODE.fullmatch(document["node"])
             and type(document["task_id"]) is str and TASK.fullmatch(document["task_id"]))
    positive(document["repository_id"])
    if "retry_of" in document:
        positive(document["retry_of"])
    from apps.demand.contracts import repository_name

    repository_name(document["repository"])
    captured = _stamp(document["captured_at"])
    _require(captured <= (now or timezone.now()))
    availability = document["availability"]
    _require(type(availability) is str and availability in AVAILABILITY)
    metrics = document["metrics"]
    _require(type(metrics) is dict and metrics.keys() <= METRICS.keys())
    for key, value in metrics.items():
        low, high = METRICS[key]
        _require(type(value) is int and low <= value <= high)
    if availability != "observed":
        _require(document["source_time"] is None and document["state"] is None
                 and document["stage"] is None and document["reason"] == ""
                 and document["diagnostic"] == "" and document["receipt_sha256"] is None
                 and document["exit_code"] is None and document["cleanup_verified"] is None and not metrics)
        return captured, None
    source = _stamp(document["source_time"])
    _require(source <= captured)
    state = document["state"]
    _require(type(state) is str and state in STATES)
    _require(type(document["stage"]) is str and document["stage"] in STATES | {"compute"})
    _require(type(document["reason"]) is str and document["reason"] in REASONS
             and type(document["diagnostic"]) is str and document["diagnostic"] in DIAGNOSTICS)
    receipt = document["receipt_sha256"]
    code = document["exit_code"]
    cleanup = document["cleanup_verified"]
    if state in TERMINAL:
        _require(type(receipt) is str and HEX.fullmatch(receipt)
                 and (code is None or (type(code) is int and -255 <= code <= 255))
                 and cleanup is True)
        _require((state == "succeeded") == (code == 0))
    else:
        _require(receipt is None and code is None and cleanup is None and document["diagnostic"] == "")
    return captured, source


def normalize_task_status(*, status, node, task_id, repository_id, repository, captured_at, diagnostic="", retry_of=None):
    """Normalize a task_status reply obtained outside Arthexis by the owner.

    This verifies producer receipt consistency, not transport authenticity.
    No raw status, provider paths, or arbitrary messages are persisted.
    """
    _require(type(status) is dict and status.get("operation") == "compute"
             and status.get("task_id") == task_id and status.get("compute_repository") == repository)
    state = status.get("state")
    _require(type(state) is str and state in STATES)
    updated = status.get("updated_at")
    _require(type(updated) in (int, float) and math.isfinite(updated) and 0 <= updated <= 253402300799)
    source_time = datetime.fromtimestamp(updated, tz=utc_timezone.utc).isoformat().replace("+00:00", "Z")
    policy = status.get("policy", {})
    _require(type(policy) is dict)
    metrics = {key: status[key] if key in status else policy[key]
               for key in METRICS if key in status or key in policy}
    pressure = status.get("pressure")
    waiting_reason = ("resource_" + pressure if type(pressure) is str
                      and pressure in {"load", "memory", "disk", "state_disk", "iowait"}
                      else "resource_pressure")
    reason = status.get("error") or (waiting_reason if state == "waiting_resources" else "")
    _require(type(reason) is str)
    reason = reason if reason in REASONS else "unknown"
    proof_hash = None
    exit_code = None
    cleanup = None
    if state in TERMINAL:
        proof = status.get("compute_receipt")
        _require(type(proof) is dict and proof.get("task_id") == task_id
                 and proof.get("repository") == repository and proof.get("state") == state
                 and proof.get("error") == status.get("error") and proof.get("cleanup_verified") is True
                 and proof.get("workspace_digest") == status.get("compute_workspace")
                 and type(proof.get("workspace_digest")) is str and HEX.fullmatch(proof["workspace_digest"])
                 and type(proof.get("request_digest")) is str and HEX.fullmatch(proof["request_digest"]))
        try:
            raw = json.dumps(proof, sort_keys=True, allow_nan=False).encode()
        except (TypeError, ValueError) as exc:
            raise ConfigurationError("Invalid producer receipt.") from exc
        _require(len(raw) <= 8192)
        proof_hash = hashlib.sha256(raw).hexdigest()
        _require(proof_hash == status.get("compute_receipt_sha256"))
        exit_code = proof.get("exit_code")
        cleanup = True
    else:
        _require(status.get("compute_receipt") is None and status.get("compute_receipt_sha256") is None)
    document = {"schema_version": 1, "provenance": PROVENANCE, "provider": PROVIDER,
                "node": node, "task_id": task_id, "repository_id": repository_id, "repository": repository,
                "captured_at": captured_at, "source_time": source_time, "availability": "observed",
                "state": state, "stage": status.get("stage"), "reason": reason, "diagnostic": diagnostic,
                "receipt_sha256": proof_hash, "exit_code": exit_code, "cleanup_verified": cleanup,
                "metrics": metrics}
    if retry_of is not None:
        document["retry_of"] = retry_of
    validate(document)
    return document


def _check(*, instance_id, occurrence, document):
    positive(instance_id)
    positive(occurrence)
    captured, source = validate(document)
    transition = Transition.objects.select_related("revision", "instance").filter(
        instance_id=instance_id, sequence=occurrence,
    ).first()
    if (transition is None or transition.revision_id != transition.instance.revision_id
            or transition.status != "active" or transition.sequence > transition.instance.version
            or transition.revision.graph["steps"][transition.target_step]["kind"] != "wait"):
        raise WorkflowConflict("External observation requires a committed wait occurrence.")
    repo = Repository.objects.filter(provider="github-inventory-v1",
                                     external_id=document["repository_id"],
                                     name=document["repository"]).first()
    if repo is None:
        raise WorkflowConflict("External repository identity unavailable.")
    # Require explicit strategic association of this repository to this workflow.
    from apps.demand.models import StrategicLink, StrategicLinkSet
    # Limit the lookup to link sets referencing the selected workflow.
    linked = StrategicLink.objects.filter(workflow_id=instance_id).select_related(
        "link_set__revision__item")[:MAX_BINDINGS + 1]
    if len(linked) > MAX_BINDINGS:
        raise WorkflowConflict("External association exceeds budget.")
    associated = False
    for entry in linked:
        rev = entry.link_set.revision
        if (rev.lifecycle != "archived" and rev.item.revisions.order_by("-number").first().pk == rev.pk
                and StrategicLinkSet.objects.filter(revision=rev).order_by("-number").first().pk == entry.link_set_id
                and StrategicLink.objects.filter(link_set=entry.link_set, repository=repo).exists()):
            associated = True
            break
    if not associated:
        raise WorkflowConflict("Repository is not linked to this workflow.")
    binding = ExternalExecution.objects.filter(provider=PROVIDER, node=document["node"],
                                                task_id=document["task_id"]).first()
    if binding is not None and (binding.occurrence_id != transition.pk or binding.repository_id != repo.pk):
        raise WorkflowConflict("External task already bound to another identity.")
    from .models import FailureRecovery

    retry = None
    if "retry_of" in document:
        retry = FailureRecovery.objects.select_related("failure__execution").filter(pk=document["retry_of"]).first()
        if (retry is None or retry.failure.execution.occurrence_id != transition.pk
                or retry.failure.execution.repository_id != repo.pk
                or retry.failure.execution.node != document["node"]
                or retry.failure.execution.task_id == document["task_id"]
                or (source is not None and source < retry.created_at)
                or captured < retry.created_at
                or ExternalExecution.objects.filter(retry_of=retry).exclude(pk=binding.pk if binding else None).exists()):
            raise WorkflowConflict("Retry must match an unused reviewed correction and occur after it.")
    if binding is not None and binding.retry_of_id != (retry.pk if retry else None):
        raise WorkflowConflict("External retry association cannot change.")
    fingerprint = digest(document)
    prior = None
    if binding is None:
        if ExternalExecution.objects.filter(occurrence__instance_id=instance_id).count() >= MAX_BINDINGS:
            raise WorkflowConflict("External task budget exceeded.")
    else:
        prior = binding.observations.filter(digest=fingerprint).first()
        if prior is not None:
            _require(prior.document == document)
        else:
            latest = binding.observations.order_by("-sequence").first()
            if latest is None or latest.sequence >= MAX_OBSERVATIONS:
                raise WorkflowConflict("External history unavailable or full.")
            if captured <= _stamp(latest.document["captured_at"]):
                raise WorkflowConflict("Out-of-order or conflicting capture.")
            last = binding.observations.filter(document__availability="observed").order_by("-sequence").first()
            if source is not None and last is not None:
                previous = last.document
                old_source = _stamp(previous["source_time"])
                # Same producer revision may be re-observed, but never rewritten.
                stable = ("state", "stage", "reason", "receipt_sha256", "exit_code", "cleanup_verified", "metrics")
                if (source < old_source or (source == old_source and any(document[k] != previous[k] for k in stable))
                        or (previous["state"] in TERMINAL and any(document[k] != previous[k] for k in stable))):
                    raise WorkflowConflict("External source regressed or conflicts.")
    return transition, repo, binding, fingerprint, prior


def _preview(*, auth, instance_id, occurrence, document):
    # Manual imports cannot assert trusted gateway provenance.
    _require(type(document) is dict and document.get("provenance") == PROVENANCE)
    transition, repo, binding, fingerprint, prior = _check(
        instance_id=instance_id, occurrence=occurrence, document=document)
    intent = {"instance_id": instance_id, "occurrence": occurrence, "transition_id": transition.pk,
              "repository_pk": repo.pk, "document_digest": fingerprint,
              "actor": auth.actor_id, "epoch": auth.owner_epoch}
    return {**intent, "approval_digest": digest(intent), "replayed": prior is not None,
            "provider_authority": False}


def preview(*, actor, instance_id, occurrence, document):
    with local_operation(actor=actor, operation="workflow.external.preview", resource=f"workflow-instance:{instance_id}") as auth:
        return _preview(auth=auth, instance_id=instance_id, occurrence=occurrence, document=document)


def commit(*, actor, instance_id, occurrence, document, expected_digest):
    with local_operation(actor=actor, operation="workflow.external.import", resource=f"workflow-instance:{instance_id}") as auth:
        view = _preview(auth=auth, instance_id=instance_id, occurrence=occurrence, document=document)
        if expected_digest != view["approval_digest"]:
            raise WorkflowConflict("External observation approval changed.")
        transition, repo, binding, fingerprint, prior = _check(
            instance_id=instance_id, occurrence=occurrence, document=document)
        return _append(auth, instance_id, transition, repo, binding, fingerprint, prior, document)


def _append(auth, instance_id, transition, repo, binding, fingerprint, prior, document):
    """Shared atomic append; caller must hold the local authority lock."""
    if prior is not None:
        return {"execution_id": binding.pk, "sequence": prior.sequence, "digest": prior.digest,
                "replayed": True, "provider_authority": False}
    if binding is None:
        binding = ExternalExecution.objects.create(occurrence=transition, repository=repo,
            provider=PROVIDER, node=document["node"], task_id=document["task_id"],
            retry_of_id=document.get("retry_of"), actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)
    tail = binding.observations.order_by("-sequence").first()
    row = ExecutionObservation.objects.create(execution=binding, sequence=tail.sequence + 1 if tail else 1,
        document=document, digest=fingerprint, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)
    from apps.events.services import publish

    publish(event_type="workflow.external.observed", producer="workflows",
            payload={"instance_id": instance_id, "execution_id": binding.pk, "sequence": row.sequence})
    return {"execution_id": binding.pk, "sequence": row.sequence, "digest": row.digest,
            "replayed": False, "provider_authority": False}


def projection(instance):
    """Internal read projection under monitor.snapshot's owner admission."""
    bindings = list(ExternalExecution.objects.filter(occurrence__instance=instance).select_related(
        "occurrence", "repository").order_by("pk")[:MAX_BINDINGS + 1])
    if len(bindings) > MAX_BINDINGS:
        raise WorkflowConflict("External projection exceeds budget.")
    results = []
    for binding in bindings:
        rows = list(binding.observations.order_by("-sequence")[:HISTORY_LIMIT])
        if not rows or binding.occurrence.revision_id != instance.revision_id:
            raise WorkflowConflict("External evidence unavailable.")
        count = binding.observations.count()
        if (count != rows[0].sequence or count > MAX_OBSERVATIONS
                or [row.sequence for row in rows] != list(range(count, count - len(rows), -1))):
            raise WorkflowConflict("External evidence sequence conflicts.")
        last = binding.observations.filter(document__availability="observed").order_by("-sequence").first()
        for row in rows + ([last] if last and last not in rows else []):
            doc = row.document
            validate(doc)
            if (digest(doc) != row.digest or doc["provider"] != binding.provider or doc["node"] != binding.node
                    or doc["task_id"] != binding.task_id or doc["repository_id"] != binding.repository.external_id
                    or doc["repository"] != binding.repository.name or doc.get("retry_of") != binding.retry_of_id):
                raise WorkflowConflict("External evidence integrity mismatch.")
        latest = rows[0].document
        freshness = latest["availability"]
        if timezone.now() - _stamp(latest["captured_at"]) > FRESHNESS:
            freshness = "stale"
        elif freshness == "observed":
            freshness = "current"
        results.append({"id": binding.pk, "occurrence": binding.occurrence.sequence,
                        "step": binding.occurrence.target_step, "provider": binding.provider, "node": binding.node,
                        "task_id": binding.task_id, "repository": binding.repository.name, "sequence": count,
                        "retry_of": binding.retry_of_id,
                        "freshness": freshness, "provenance": latest["provenance"],
                        "last_observed": last.document if last else None,
                        "history": [{"sequence": row.sequence, "document": row.document, "digest": row.digest,
                                     "received_at": row.received_at.isoformat()} for row in rows],
                        "provider_authority": False})
    return results
