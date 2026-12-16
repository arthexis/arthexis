"""Owner-bound observation refresh contract; no scheduler or network client."""
import json
from datetime import timedelta

from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.governance.services import authorize, local_operation

from . import external_observations as evidence
from .definitions import WorkflowConflict, positive
from .models import ExternalExecution

TIMEOUT_SECONDS = 15
INTERVAL_SECONDS = 60
MAX_BACKOFF_SECONDS = 300
MAX_REPLY_BYTES = 16384


def _binding(auth, execution_id):
    positive(execution_id)
    row = ExternalExecution.objects.select_related(
        "occurrence__instance", "repository").filter(pk=execution_id).first()
    if row is None or row.actor_id != auth.actor_id or row.owner_epoch != auth.owner_epoch:
        raise PermissionDenied("Current owner binding required.")
    occurrence = row.occurrence
    if (occurrence.instance.status != "active" or occurrence.sequence != occurrence.instance.version):
        raise WorkflowConflict("Refresh requires the current wait occurrence.")
    tail = row.observations.order_by("-sequence").first()
    if tail is None or evidence.digest(tail.document) != tail.digest:
        raise WorkflowConflict("Missing or conflicting observation history.")
    evidence._check(instance_id=occurrence.instance_id, occurrence=occurrence.sequence,
                    document=tail.document)
    return row, tail


def _delay(row):
    failures = 0
    for item in row.observations.order_by("-sequence")[:4]:
        if (item.document["provenance"] != evidence.AUTHENTICATED_PROVENANCE
                or item.document["availability"] == "observed"):
            break
        failures += 1
    return timedelta(seconds=min(MAX_BACKOFF_SECONDS, INTERVAL_SECONDS * 2**failures))


def candidate(*, actor, execution_id):
    """Return one due read intent; never perform I/O or grant provider access."""
    auth = authorize(actor=actor, operation="workflow.external.preview",
                     resource=f"external-execution:{execution_id}")
    row, tail = _binding(auth, execution_id)
    if (tail.document["provenance"] == evidence.AUTHENTICATED_PROVENANCE
            and tail.document["state"] in evidence.TERMINAL):
        return None
    if tail.sequence >= evidence.MAX_OBSERVATIONS:
        return None
    if timezone.now() < evidence._stamp(tail.document["captured_at"]) + _delay(row):
        return None
    return {"execution_id": row.pk, "expected_tail": tail.digest,
            "node": row.node, "task_id": row.task_id, "repository": row.repository.name,
            "operation": "agentops.task_status", "timeout_seconds": TIMEOUT_SECONDS}


def _document(row, receipt):
    evidence._require(type(receipt) is dict and set(receipt) ==
                      {"request_id", "node", "task_id", "repository", "captured_at", "availability", "status"})
    evidence._require((receipt["node"], receipt["task_id"], receipt["repository"]) ==
                      (row.node, row.task_id, row.repository.name))
    captured = evidence._stamp(receipt["captured_at"])
    evidence._require(timezone.now() - evidence.FRESHNESS <= captured <= timezone.now())
    try:
        raw = json.dumps(receipt, allow_nan=False, ensure_ascii=True)
    except (TypeError, ValueError, RecursionError) as exc:
        raise WorkflowConflict("Invalid refresh receipt.") from exc
    evidence._require(len(raw) <= MAX_REPLY_BYTES)
    availability = receipt["availability"]
    evidence._require(type(availability) is str and availability in evidence.AVAILABILITY)
    identity = dict(node=row.node, task_id=row.task_id, repository_id=row.repository.external_id,
                    repository=row.repository.name, captured_at=receipt["captured_at"])
    if availability == "observed":
        document = evidence.normalize_task_status(status=receipt["status"], **identity,
                                                  retry_of=row.retry_of_id)
    else:
        evidence._require(receipt["status"] is None)
        document = dict(identity, schema_version=1, provider=evidence.PROVIDER,
                        availability=availability, source_time=None, state=None, stage=None,
                        reason="", diagnostic="", receipt_sha256=None, exit_code=None,
                        cleanup_verified=None, metrics={})
        if row.retry_of_id is not None:
            document["retry_of"] = row.retry_of_id
    document.update(provenance=evidence.AUTHENTICATED_PROVENANCE,
                    source_request_id=receipt["request_id"])
    evidence.validate(document)
    return document


def accept_gateway_receipt(*, actor, execution_id, expected_tail, receipt):
    """Private consumer only, after independent gateway receipt resolution.

    Only the fixed relay may enrich the public refresh operation. The gateway
    must verify the bound task, operation and target before passing a receipt. No remote I/O
    occurs under the existing governance transaction.
    """
    with local_operation(actor=actor, operation="workflow.external.import",
                         resource=f"external-execution:{execution_id}") as auth:
        row, tail = _binding(auth, execution_id)
        document = _document(row, receipt)
        previous = row.observations.filter(document__source_request_id=receipt["request_id"]).first()
        if previous is not None:
            if previous.document != document or previous.digest != evidence.digest(document):
                raise WorkflowConflict("Refresh receipt conflicts.")
        elif (tail.digest != expected_tail
              or candidate(actor=actor, execution_id=execution_id) is None
              or evidence._stamp(document["captured_at"]) <
              evidence._stamp(tail.document["captured_at"]) + _delay(row)):
            raise WorkflowConflict("Refresh plan changed or is not due.")
        occurrence = row.occurrence
        result = evidence._check(instance_id=occurrence.instance_id,
                                 occurrence=occurrence.sequence, document=document)
        if result[2] is None or result[2].pk != row.pk:
            raise WorkflowConflict("Refresh binding changed.")
        return evidence._append(auth, occurrence.instance_id, *result, document)
