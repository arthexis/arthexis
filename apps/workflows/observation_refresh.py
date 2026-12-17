"""Owner-bound observation refresh contract; no scheduler or network client."""
import json
from datetime import timedelta

from django.core.exceptions import PermissionDenied
from django.db.models import F
from django.utils import timezone

from apps.events.models import EventEnvelope
from apps.governance.models import ExternalAccount
from apps.governance.services import authorize, local_operation

from . import external_observations as evidence
from .definitions import WorkflowConflict, positive
from .models import ExternalExecution

TIMEOUT_SECONDS = 15
INTERVAL_SECONDS = 60
MAX_BACKOFF_SECONDS = 300
MAX_REPLY_BYTES = 16384
MAX_DELIVERY_PAGE = 4
MAX_EXECUTION_ID = 2**53 - 1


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
        if (item.document["provenance"] not in evidence.AUTHENTICATED_PROVENANCES
                or item.document["availability"] == "observed"):
            break
        failures += 1
    return timedelta(seconds=min(MAX_BACKOFF_SECONDS, INTERVAL_SECONDS * 2**failures))


def candidate(*, actor, execution_id):
    """Return one due read intent; never perform I/O or grant provider access."""
    auth = authorize(actor=actor, operation="workflow.external.preview",
                     resource=f"external-execution:{execution_id}")
    row, tail = _binding(auth, execution_id)
    if (tail.document["provenance"] in evidence.AUTHENTICATED_PROVENANCES
            and tail.document["state"] in evidence.TERMINAL):
        return None
    if tail.sequence >= evidence.MAX_OBSERVATIONS:
        return None
    if timezone.now() < evidence._stamp(tail.document["captured_at"]) + _delay(row):
        return None
    return {"execution_id": row.pk, "expected_tail": tail.digest,
            "node": row.node, "task_id": row.task_id, "repository": row.repository.name,
            "operation": "agentops.task_status", "timeout_seconds": TIMEOUT_SECONDS}


def _delivery_hint(plan):
    if plan is None:
        return None
    return {key: plan[key] for key in ("execution_id", "expected_tail")}


def event_hint(*, actor, event_id):
    """Resolve an existing outbox event to a due hint, never to authority.

    The caller must already have an authenticated owner context. The event
    carries no provider receipt, principal, credential or execution grant.
    A delivered event can be stale or not yet due; lifecycle reconciliation
    uses due_hints for missed notifications and the ordinary cadence.
    """
    auth = authorize(actor=actor, operation="workflow.external.preview",
                     resource="external-observation-delivery")
    envelope = EventEnvelope.objects.filter(
        event_id=event_id, event_type="workflow.external.observed",
        producer="workflows").first()
    if envelope is None:
        return None
    payload = envelope.payload
    if (type(payload) is not dict
            or set(payload) != {"instance_id", "execution_id", "sequence"}
            or any(type(value) is not int or not 0 < value <= MAX_EXECUTION_ID
                   for value in payload.values())):
        return None
    row, tail = _binding(auth, payload["execution_id"])
    if (row.node != "gway-001" or row.provider != evidence.PROVIDER
            or row.occurrence.instance_id != payload["instance_id"]
            or tail.sequence != payload["sequence"]):
        return None
    plan = candidate(actor=actor, execution_id=row.pk)
    if plan is None or plan["expected_tail"] != tail.digest:
        return None
    return _delivery_hint(plan)


def due_hints(*, actor, after_id=0, limit=MAX_DELIVERY_PAGE):
    """One bounded owner-scoped page for an already-admitted lifecycle.

    No timer, queue, claim or provider read is created here. Page by examined
    ID, including not-due/terminal bindings, so they cannot hide later work.
    The existing candidate and append boundaries still decide each refresh.
    """
    auth = authorize(actor=actor, operation="workflow.external.preview",
                     resource="external-observation-delivery")
    if (type(after_id) is not int or not 0 <= after_id <= MAX_EXECUTION_ID
            or type(limit) is not int or not 1 <= limit <= MAX_DELIVERY_PAGE):
        raise ValueError("Invalid delivery page.")
    ids = list(ExternalExecution.objects.filter(
        pk__gt=after_id, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch,
        node="gway-001", provider=evidence.PROVIDER,
        occurrence__instance__status="active",
        occurrence__sequence=F("occurrence__instance__version"),
    ).order_by("pk").values_list("pk", flat=True)[:limit])
    hints = []
    for execution_id in ids:
        hint = _delivery_hint(candidate(actor=actor, execution_id=execution_id))
        if hint is not None:
            hints.append(hint)
    return {"hints": hints, "next_cursor": ids[-1] if len(ids) == limit else None}


def _document(row, receipt, *, provenance):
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
    document.update(provenance=provenance,
                    source_request_id=receipt["request_id"])
    evidence.validate(document)
    return document


def accept_gateway_receipt(*, actor, execution_id, expected_tail, receipt):
    """Private consumer only, after independent gateway receipt resolution.

    Only the fixed relay may enrich the public refresh operation. The gateway
    must verify the bound task, operation and target before passing a receipt. No remote I/O
    occurs under the existing governance transaction.
    """
    return _accept_receipt(actor=actor, execution_id=execution_id, expected_tail=expected_tail,
                           receipt=receipt, provenance=evidence.AUTHENTICATED_PROVENANCE)


def _collector_account(auth):
    accounts = list(ExternalAccount.objects.filter(
        provider="gway-remote", owner_epoch=auth.owner_epoch, revoked_at__isnull=True,
    ).order_by("pk")[:2])
    if len(accounts) != 1:
        raise PermissionDenied("Collector owner association unavailable.")
    return {"id": accounts[0].pk, "version": accounts[0].version}


def collector_page(*, actor, owner_epoch, after_id):
    auth = authorize(actor=actor, operation="workflow.external.collect",
                     resource="external-observation-delivery")
    if type(owner_epoch) is not int or auth.owner_epoch != owner_epoch:
        raise PermissionDenied("Collector owner epoch changed.")
    _collector_account(auth)
    return due_hints(actor=actor, after_id=after_id)


def collector_plan(*, actor, owner_epoch, hint):
    """Private owner-local collector preflight; no remote provider authority."""
    auth = authorize(actor=actor, operation="workflow.external.collect",
                     resource="external-observation-delivery")
    if type(owner_epoch) is not int or auth.owner_epoch != owner_epoch:
        raise PermissionDenied("Collector owner epoch changed.")
    association = _collector_account(auth)
    evidence._require(type(hint) is dict and set(hint) == {"execution_id", "expected_tail"}
                      and type(hint["expected_tail"]) is str
                      and evidence.HEX.fullmatch(hint["expected_tail"]))
    plan = candidate(actor=actor, execution_id=hint["execution_id"])
    if plan is None or plan["expected_tail"] != hint["expected_tail"]:
        return {"plan": None, "association": association}
    if plan["node"] != "gway-001":
        raise PermissionDenied("Collector source unavailable.")
    return {"plan": plan, "association": association}


def accept_collector_receipt(*, actor, owner_epoch, association, execution_id, expected_tail, receipt):
    """Only the private trusted OS collector command may call this adapter.

    The configured owner anchors the binding, not the machine's identity.
    Collector provenance and the dedicated audit operation distinguish this
    from a human OAuth or gateway-authenticated append.
    """
    return _accept_receipt(actor=actor, execution_id=execution_id, expected_tail=expected_tail,
                           receipt=receipt, provenance=evidence.COLLECTOR_PROVENANCE,
                           expected_epoch=owner_epoch, association=association)


def _accept_receipt(*, actor, execution_id, expected_tail, receipt, provenance, expected_epoch=None, association=None):
    collector = provenance == evidence.COLLECTOR_PROVENANCE
    operation = "workflow.external.collect" if collector else "workflow.external.import"
    with local_operation(actor=actor, operation=operation,
                         resource=f"external-execution:{execution_id}", audit_local=collector) as auth:
        if collector and (type(expected_epoch) is not int or auth.owner_epoch != expected_epoch):
            raise PermissionDenied("Collector owner epoch changed.")
        if collector and (type(association) is not dict
                          or set(association) != {"id", "version"}
                          or any(type(value) is not int for value in association.values())
                          or association != _collector_account(auth)):
            raise PermissionDenied("Collector owner association changed.")
        row, tail = _binding(auth, execution_id)
        if collector and row.node != "gway-001":
            raise PermissionDenied("Collector source unavailable.")
        document = _document(row, receipt, provenance=provenance)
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
