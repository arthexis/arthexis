"""Failure history and explicit owner-reviewed return to a waiting step."""

import re
from collections import Counter

from apps.configuration.codec import ConfigurationError, digest
from apps.events.services import publish
from apps.governance.services import local_operation

from .definitions import WorkflowConflict, positive
from .external_observations import projection, validate, _stamp
from .models import ExecutionObservation, FailureRecovery, WorkflowInstance

CORRECTIONS = ("source-fixed", "configuration-fixed", "dependency-fixed", "infrastructure-fixed", "other-reviewed")
REFERENCE = re.compile(r"(?:commit:[0-9a-f]{40}|issue:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[1-9][0-9]{0,9})")


def _first_failure(execution_id):
    return ExecutionObservation.objects.filter(execution_id=execution_id,
        document__availability="observed", document__state__in=("failed", "cancelled")).select_related(
        "execution__occurrence", "execution__repository").order_by("sequence").first()


def _failure_row(task):
    row = _first_failure(task["id"])
    if row is None:
        raise WorkflowConflict("Failed task lacks terminal evidence.")
    doc = row.document
    validate(doc)
    binding = row.execution
    if (row.digest != digest(doc) or doc["task_id"] != binding.task_id
            or doc["node"] != binding.node or doc["repository_id"] != binding.repository.external_id
            or doc["repository"] != binding.repository.name or doc["provider"] != binding.provider
            or doc.get("retry_of") != binding.retry_of_id):
        raise WorkflowConflict("Failure evidence conflicts.")
    recovery = FailureRecovery.objects.filter(failure=row).first()
    return {"execution_id": task["id"], "occurrence": task["occurrence"], "step": task["step"],
            "repository": task["repository"], "node": task["node"], "task_id": task["task_id"],
            "observation_id": row.pk, "observation_digest": row.digest,
            "failed_at": doc["source_time"], "recorded_at": row.received_at.isoformat(),
            "cause": doc["diagnostic"] if doc["diagnostic"] not in ("", "unknown") else doc["reason"] or "unknown",
            "reason": doc["reason"], "diagnostic": doc["diagnostic"], "state": doc["state"],
            "receipt_sha256": doc["receipt_sha256"], "exit_code": doc["exit_code"],
            "recovery": ({"id": recovery.pk, "correction": recovery.correction, "reference": recovery.reference,
                          "reviewed_at": recovery.created_at.isoformat().replace("+00:00", "Z"),
                          "approval_digest": recovery.approval_digest,
                          "seconds_to_review": max(0, int((recovery.created_at - _stamp(doc["source_time"])).total_seconds()))}
                         if recovery else None)}


def summarize(instance, tasks=None):
    """One failure per distinct task, even after repeated terminal observations."""
    tasks = projection(instance) if tasks is None else tasks
    failures = [_failure_row(task) for task in tasks
                if (task["last_observed"] or {}).get("state") in ("failed", "cancelled")]
    current = [task for task in tasks if task["occurrence"] == instance.version]
    current_failures = [row for row in failures if row["occurrence"] == instance.version]
    unresolved = [row for row in current_failures if row["recovery"] is None]
    # A retry is explicitly associated with one correction. Follow its chain
    # through successive failures instead of treating a different successful
    # task on the same node as a replacement.
    replacements = {task["retry_of"]: task for task in current if task["retry_of"] is not None}
    failures_by_task = {row["execution_id"]: row for row in current_failures}
    def resolved(row):
        seen = set()
        while row["recovery"] is not None:
            recovery = row["recovery"]
            if recovery["id"] in seen:
                raise WorkflowConflict("Retry chain conflicts.")
            seen.add(recovery["id"])
            task = replacements.get(recovery["id"])
            if task is None:
                return False
            last = task["last_observed"] or {}
            if (task["repository"] != row["repository"] or task["node"] != row["node"]
                    or (last and _stamp(last["source_time"]) < _stamp(recovery["reviewed_at"]))):
                raise WorkflowConflict("Retry identity conflicts.")
            if last.get("state") == "succeeded":
                return True
            if last.get("state") not in ("failed", "cancelled"):
                return False
            row = failures_by_task[task["id"]]
        return False

    pending = [row for row in current_failures if row["recovery"] is not None and not resolved(row)]
    ongoing = [task for task in current if (task["last_observed"] or {}).get("state")
               not in ("failed", "succeeded", "cancelled")]
    if instance.status != "active":
        state = instance.status
    elif unresolved:
        state = "blocked"
    elif any(task["freshness"] != "current" or (task["last_observed"] or {}).get("state") == "uncertain"
             for task in ongoing):
        state = "unknown"
    elif ongoing:
        states = {(task["last_observed"] or {}).get("state") for task in ongoing}
        if states <= {"queued", "waiting_resources"}:
            state = "waiting_resources" if "waiting_resources" in states else "queued"
        else:
            state = "in_progress"
    elif pending:
        state = "ready_for_retry"
    elif current:
        state = "verified_success"
    else:
        state = "waiting"
    causes = Counter(row["cause"] for row in failures if row["state"] == "failed")
    return {"state": state, "step": instance.step, "occurrence": instance.version,
            "failures": failures, "failure_count": sum(row["state"] == "failed" for row in failures),
            "cancelled_count": sum(row["state"] == "cancelled" for row in failures),
            "recovered_count": sum(row["recovery"] is not None for row in failures),
            "by_cause": [{"cause": cause, "count": count} for cause, count in sorted(causes.items())],
            "unresolved": [row["execution_id"] for row in unresolved],
            "awaiting_retry": [row["execution_id"] for row in pending],
            "retry_slots": [{"recovery_id": row["recovery"]["id"], "execution_id": row["execution_id"]}
                            for row in pending if row["recovery"]["id"] not in replacements]}


def require_route_ready(instance):
    """Only observed occurrences are gated. Cancellation remains separate."""
    state = summarize(instance)["state"]
    if state in ("blocked", "ready_for_retry", "queued", "waiting_resources", "in_progress", "unknown"):
        raise WorkflowConflict("External attempt unresolved; review recovery and successful retry evidence.")


def _intent(*, auth, instance_id, execution_id, correction, reference):
    positive(instance_id)
    positive(execution_id)
    if type(correction) is not str or correction not in CORRECTIONS:
        raise ConfigurationError("Select a reviewed correction category.")
    if type(reference) is not str or len(reference) > 160 or (reference and not REFERENCE.fullmatch(reference)):
        raise ConfigurationError("Use an optional commit or issue reference.")
    instance = WorkflowInstance.objects.filter(pk=instance_id).first()
    if instance is None or instance.status != "active":
        raise WorkflowConflict("Active workflow unavailable.")
    state = summarize(instance)
    failure = next((row for row in state["failures"] if row["execution_id"] == execution_id
                    and row["occurrence"] == instance.version), None)
    if failure is None:
        raise WorkflowConflict("Current failed attempt unavailable.")
    intent = {"instance_id": instance_id, "occurrence": instance.version, "execution_id": execution_id,
              "failure_id": failure["observation_id"], "failure_digest": failure["observation_digest"],
              "correction": correction, "reference": reference, "actor": auth.actor_id, "epoch": auth.owner_epoch}
    approval = digest(intent)
    prior = failure["recovery"]
    if prior and prior["approval_digest"] != approval:
        raise WorkflowConflict("Recovery already recorded; historical review is immutable.")
    return {**intent, "approval_digest": approval, "cause": failure["cause"],
            "step": instance.step, "attempt_state": failure["state"], "replayed": prior is not None, "provider_authority": False}


def preview(*, actor, instance_id, execution_id, correction, reference=""):
    with local_operation(actor=actor, operation="workflow.failure.preview", resource=f"workflow-instance:{instance_id}") as auth:
        return _intent(auth=auth, instance_id=instance_id, execution_id=execution_id,
                       correction=correction, reference=reference)


def commit(*, actor, instance_id, execution_id, correction, reference="", expected_digest):
    with local_operation(actor=actor, operation="workflow.failure.recover", resource=f"workflow-instance:{instance_id}") as auth:
        intent = _intent(auth=auth, instance_id=instance_id, execution_id=execution_id,
                         correction=correction, reference=reference)
        if intent["approval_digest"] != expected_digest:
            raise WorkflowConflict("Exact recovery approval changed.")
        if intent["replayed"]:
            row = FailureRecovery.objects.get(failure_id=intent["failure_id"])
        else:
            row = FailureRecovery.objects.create(failure_id=intent["failure_id"], actor_id=auth.actor_id,
                owner_epoch=auth.owner_epoch, correction=correction, reference=reference, approval_digest=expected_digest)
            publish(event_type="workflow.failure.recovered", producer="workflows",
                    payload={"instance_id": instance_id, "execution_id": execution_id, "recovery_id": row.pk})
        return {"recovery_id": row.pk, "replayed": intent["replayed"], "provider_authority": False}
