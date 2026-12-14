"""Private product feedback services. No network adapter or credential issuance."""

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone as utc
from uuid import UUID, uuid4, uuid5

from django.core.exceptions import PermissionDenied
from django.db.models import F
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, canonical_json, digest, loads
from apps.governance.services import GovernanceConflict, _atomic, local_operation

from . import services as demand
from .models import (DemandItem, FeedbackCohort, FeedbackErasure, FeedbackQuota, FeedbackReceipt,
                     FeedbackText, FeedbackTriage, Issue, ProductComponent, ProductRelease)
from .products import _int

CODES = {
    "error": ("timeout", "connection_failure", "validation_failure", "unexpected_failure", "resource_limit"),
    "incident": ("availability", "incorrect_result", "performance", "compatibility", "other"),
    "suggestion": ("usability", "feature", "documentation", "accessibility", "other"),
}
SEVERITIES = ("low", "normal", "high", "critical")
STATUSES = ("reviewed", "linked", "dismissed", "resolved")
PRODUCT_DAILY_LIMIT = 100
REPORTER_DAILY_LIMIT = 20
TEXT_RETENTION_DAYS = 30
# Fixed-code telemetry never contains text. Manual text is deliberately narrow,
# not an assurance that arbitrary natural language can be anonymized.
SENSITIVE = re.compile(
    r"(?i)(https?://|www\.|@|[\\/]|\b(?:password|passwd|secret|token|bearer|api[-_ ]?key|authorization|cookie|credential|private[-_ ]?key)\b|"
    r"\b[0-9a-f]{16,}\b|\d{5,}|[A-Za-z0-9_-]{24,})"
)


def _summary(value, *, required=False):
    if type(value) is not str or len(value) > 240:
        raise ConfigurationError("Invalid bounded summary.")
    value = unicodedata.normalize("NFKC", value).strip()
    if (len(value) > 240 or (required and not value)
            or any(unicodedata.category(c).startswith("C") for c in value)
            or SENSITIVE.search(value)):
        raise ConfigurationError("Summary must omit sensitive or machine diagnostic data.")
    return value


def _uuid(value):
    try:
        parsed = UUID(value)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ConfigurationError("Canonical event UUID required.") from exc
    if str(parsed) != value or parsed.version != 4:
        raise ConfigurationError("Random canonical event UUID required.")
    return parsed


def _timestamp(value):
    if type(value) is not str or len(value) > 40 or not value.endswith("Z"):
        raise ConfigurationError("Explicit UTC timestamp required.")
    try:
        stamp = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ConfigurationError("Invalid observation timestamp.") from exc
    return stamp


@dataclass(frozen=True)
class FixtureReporter:
    """Trusted in-process binding only. Never construct from an untrusted envelope.

    No reporter token, public endpoint, external account or workspace role exists.
    """
    product_id: int
    reporter_id: UUID
    mode: str


def _receipt(row):
    return {"receipt_id": str(row.receipt_id), "status": "accepted"}


def _submit(principal, envelope):
    if (type(principal) is not FixtureReporter or type(principal.reporter_id) is not UUID
            or principal.reporter_id.version not in (4, 5)):
        raise PermissionDenied("Product-bound fixture required.")
    _int(principal.product_id)
    if principal.mode not in ("manual", "telemetry"):
        raise PermissionDenied("Unknown fixture capability.")
    fields = {"schema_version", "product_id", "release_id", "component_id", "event_id",
              "kind", "code", "severity", "observed_at", "summary"}
    if type(envelope) is not dict or envelope.keys() != fields:
        raise ConfigurationError("Closed feedback envelope required.")
    if len(canonical_json(envelope).encode("utf-8")) > 4096 or type(envelope["schema_version"]) is not int or envelope["schema_version"] != 1:
        raise ConfigurationError("Unsupported feedback envelope.")
    product_id = _int(envelope["product_id"])
    if product_id != principal.product_id:
        raise PermissionDenied("Product scope mismatch.")
    release_id, component_id = _int(envelope["release_id"]), _int(envelope["component_id"])
    kind, code, severity = envelope["kind"], envelope["code"], envelope["severity"]
    if (type(kind) is not str or kind not in CODES or type(code) is not str or code not in CODES[kind]
            or type(severity) is not str or severity not in SEVERITIES):
        raise ConfigurationError("Unsupported diagnostic classification.")
    if (principal.mode == "telemetry") != (kind == "error"):
        raise PermissionDenied("Reporter capability mismatch.")
    summary = _summary(envelope["summary"], required=kind != "error")
    if kind == "error" and envelope["summary"] != "":
        raise ConfigurationError("Telemetry accepts fixed diagnostic codes only.")
    event_id = _uuid(envelope["event_id"])
    observed = _timestamp(envelope["observed_at"])
    reporter = digest({"domain": "feedback-fixture-reporter-v1", "product": product_id,
                       "opaque_id": str(principal.reporter_id)})
    # Request digest binds the normalized, accepted envelope; no raw diagnostic material.
    fingerprint = digest({"domain": "feedback-cohort-v1", "product": product_id, "release": release_id,
                          "component": component_id, "kind": kind, "code": code})
    request_digest = digest({**envelope, "summary": summary, "observed_at": observed.isoformat()})
    with _atomic():
        # A no-op write precedes domain reads, serializing quota and replay checks on SQLite.
        FeedbackQuota.objects.filter(product_id=product_id).update(day=F("day"))
        now = timezone.now()
        day = now.astimezone(utc.utc).date()
        release = ProductRelease.objects.filter(pk=release_id, product_id=product_id,
                                               revision__product_id=product_id).first()
        if release is None or not ProductComponent.objects.filter(pk=component_id, revision_id=release.revision_id).exists():
            raise PermissionDenied("Release or component outside product scope.")
        prior = FeedbackReceipt.objects.filter(product_id=product_id, reporter_digest=reporter, event_id=event_id).first()
        if prior:
            if prior.request_digest != request_digest:
                raise GovernanceConflict("Event identity conflicts with retained receipt.")
            return _receipt(prior)
        if not now - timedelta(days=7) <= observed <= now + timedelta(minutes=5):
            raise ConfigurationError("Observation outside accepted time window.")
        FeedbackQuota.objects.get_or_create(product_id=product_id, day=day)
        start = datetime.combine(day, datetime.min.time(), tzinfo=utc.utc)
        daily = FeedbackReceipt.objects.filter(product_id=product_id, received_at__gte=start,
                                               received_at__lt=start+timedelta(days=1))
        if daily.count() >= PRODUCT_DAILY_LIMIT or daily.filter(reporter_digest=reporter).count() >= REPORTER_DAILY_LIMIT:
            raise ConfigurationError("Fixture intake quota exceeded.")
        cohort, _ = FeedbackCohort.objects.get_or_create(fingerprint=fingerprint,
            defaults={"product_id": product_id, "release_id": release_id, "component_id": component_id,
                      "kind": kind, "code": code})
        receipt = FeedbackReceipt.objects.create(cohort=cohort, product_id=product_id,
            reporter_digest=reporter, event_id=event_id, receipt_id=uuid4(), request_digest=request_digest,
            severity=severity, observed_at=observed)
        if summary:
            FeedbackText.objects.create(receipt=receipt, summary=summary,
                                        expires_at=now+timedelta(days=TEXT_RETENTION_DAYS))
        return _receipt(receipt)


def submit_fixture(*, principal, body):
    """Bounded JSON-only entry for explicitly constructed reporter fixtures."""
    if type(body) is not str or len(body) > 4096:
        raise ConfigurationError("Feedback envelope exceeds byte budget.")
    try:
        size = len(body.encode("utf-8"))
    except UnicodeError as exc:
        raise ConfigurationError("Invalid feedback encoding.") from exc
    if size > 4096:
        raise ConfigurationError("Feedback envelope exceeds byte budget.")
    return _submit(principal, loads(body))


def submit_manual(*, actor, command_id, envelope):
    """Owner-approved local manual report; never a product-user workspace grant."""
    if type(command_id) is not UUID or type(envelope) is not dict:
        raise ConfigurationError("Exact command required.")
    if envelope.get("event_id") != str(command_id):
        raise ConfigurationError("Manual event must match approved command.")
    with local_operation(actor=actor, operation="feedback.manual", resource="feedback") as auth:
        reporter = uuid5(UUID("cebb24f2-97bd-4a23-9ff7-8727554d80b1"), f"{auth.actor_id}:{auth.owner_epoch}")
        return _submit(FixtureReporter(envelope.get("product_id"), reporter, "manual"), envelope)


def _triage_view(row):
    return {"cohort_id": row.cohort_id, "number": row.number, "status": row.status,
            "reviewed_through_id": row.reviewed_through_id,
            "demand_id": row.demand_id, "issue_id": row.issue_id, "reason": row.reason,
            "actor_id": row.actor_id, "owner_epoch": row.owner_epoch, "digest": row.request_digest}


def _cohort(pk):
    _int(pk)
    row = FeedbackCohort.objects.filter(pk=pk).first()
    if row is None:
        raise ConfigurationError("Unknown feedback cohort.")
    return row


def inbox(*, actor, product_id, after_id=0, limit=30):
    _int(product_id)
    _int(after_id, minimum=0)
    _int(limit, maximum=30)
    with local_operation(actor=actor, operation="feedback.inbox", resource="feedback"):
        rows = list(FeedbackCohort.objects.filter(product_id=product_id, pk__gt=after_id)
                    .select_related("release", "component").order_by("pk")[:limit+1])
        values = []
        for row in rows[:limit]:
            latest = row.triage.order_by("-number").first()
            values.append({"cohort_id": row.pk, "product_id": row.product_id, "release_id": row.release_id,
                "component_id": row.component_id, "kind": row.kind, "code": row.code,
                "fingerprint": row.fingerprint, "count": row.receipts.count(),
                "latest_receipt_id": row.receipts.order_by("-pk").values_list("pk", flat=True).first(),
                "unreviewed_count": row.receipts.filter(pk__gt=latest.reviewed_through_id).count() if latest else row.receipts.count(),
                "latest_received_at": row.receipts.order_by("-received_at").first().received_at.isoformat(),
                "triage": _triage_view(latest) if latest else None})
        return {"cohorts": values, "next_cursor": rows[limit-1].pk if len(rows)>limit else None}


def receipts(*, actor, cohort_id, after_id=0, limit=30):
    _int(after_id, minimum=0)
    _int(limit, maximum=30)
    with local_operation(actor=actor, operation="feedback.receipts", resource="feedback"):
        cohort = _cohort(cohort_id)
        rows = list(cohort.receipts.filter(pk__gt=after_id).select_related("text").order_by("pk")[:limit+1])
        values = []
        now = timezone.now()
        for row in rows[:limit]:
            body = getattr(row, "text", None)
            values.append({"id": row.pk, "receipt_id": str(row.receipt_id), "severity": row.severity,
                "observed_at": row.observed_at.isoformat(), "received_at": row.received_at.isoformat(),
                "summary": body.summary if body and body.expires_at > now else None,
                "text_state": "available" if body and body.expires_at > now else "expired" if body else "absent"})
        return {"receipts": values, "next_cursor": rows[limit-1].pk if len(rows)>limit else None}


def triage(*, actor, cohort_id, expected_number, reviewed_through_id, status, demand_id, issue_id, record_id, demand_kind, reason, command_id):
    _int(expected_number, minimum=0, maximum=2**31-2)
    _int(reviewed_through_id)
    if status not in STATUSES or type(command_id) is not UUID:
        raise ConfigurationError("Invalid triage command.")
    reason = _summary(reason, required=True)
    for pk in (demand_id, issue_id, record_id):
        if pk is not None:
            _int(pk)
    if ((record_id is not None and (demand_id is not None or demand_kind not in ("proposal", "request")))
            or (record_id is None and demand_kind is not None)):
        raise ConfigurationError("Select existing demand or explicit typed record creation.")
    if status in ("linked", "resolved") and all(pk is None for pk in (demand_id, issue_id, record_id)):
        raise ConfigurationError("Linked or resolved requires retained work evidence.")
    if status in ("reviewed", "dismissed") and any(pk is not None for pk in (demand_id, issue_id, record_id)):
        raise ConfigurationError("Select linked or resolved to associate work.")
    fingerprint = digest({"cohort": cohort_id, "expected": expected_number, "reviewed_through_id": reviewed_through_id, "status": status,
                          "demand": demand_id, "issue": issue_id, "record": record_id,
                          "kind": demand_kind, "reason": reason})
    with local_operation(actor=actor, operation="feedback.triage", resource="feedback") as auth:
        cohort = _cohort(cohort_id)
        prior = FeedbackTriage.objects.filter(command_id=command_id).first()
        if prior:
            if prior.request_digest != fingerprint or prior.actor_id != auth.actor_id or prior.owner_epoch != auth.owner_epoch:
                raise GovernanceConflict("Triage command conflicts.")
            return _triage_view(prior)
        latest = cohort.triage.order_by("-number").first()
        if expected_number != (latest.number if latest else 0):
            raise GovernanceConflict("Triage revision changed.")
        if reviewed_through_id != cohort.receipts.order_by("-pk").values_list("pk", flat=True).first():
            raise GovernanceConflict("Feedback membership changed; review new reports.")
        if issue_id is not None:
            from . import github_work

            github_work.evidence(Issue.objects.filter(pk=issue_id).values_list("repository_id", flat=True),
                                 key=f"dispatch:{command_id}")
        if issue_id is not None and not Issue.objects.filter(pk=issue_id,
                repository_id=cohort.component.repository_id, repository__enabled=True).exists():
            raise ConfigurationError("Issue outside reviewed component repository.")
        if demand_id is not None and not DemandItem.objects.filter(pk=demand_id).exists():
            raise ConfigurationError("Unknown demand.")
        if record_id is not None:
            demand_id = demand.create_demand(actor=actor, record_id=record_id, kind=demand_kind).pk
        if demand_id is not None and issue_id is not None:
            demand.link_issue(actor=actor, demand_id=demand_id, issue_id=issue_id)
        row = FeedbackTriage.objects.create(cohort=cohort, number=expected_number+1, status=status, reviewed_through_id=reviewed_through_id,
            demand_id=demand_id, issue_id=issue_id, reason=reason, command_id=command_id,
            request_digest=fingerprint, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)
        return _triage_view(row)


def history(*, actor, cohort_id, after_id=0, limit=30):
    _int(after_id, minimum=0)
    _int(limit, maximum=30)
    with local_operation(actor=actor, operation="feedback.history", resource="feedback"):
        cohort = _cohort(cohort_id)
        rows = list(cohort.triage.filter(number__gt=after_id).order_by("number")[:limit+1])
        return {"revisions": [_triage_view(row) for row in rows[:limit]],
                "next_cursor": rows[limit-1].number if len(rows)>limit else None}


def erase_text(*, actor, receipt_pk, command_id):
    _int(receipt_pk)
    if type(command_id) is not UUID:
        raise ConfigurationError("Exact erasure command required.")
    with local_operation(actor=actor, operation="feedback.erase", resource="feedback") as auth:
        prior = FeedbackErasure.objects.filter(command_id=command_id).first()
        if prior:
            if prior.receipt_id != receipt_pk or prior.actor_id != auth.actor_id or prior.owner_epoch != auth.owner_epoch:
                raise GovernanceConflict("Erasure identity conflicts.")
            return {"receipt_pk": receipt_pk, "erased": True}
        body = FeedbackText.objects.filter(receipt_id=receipt_pk).first()
        if body is None:
            raise ConfigurationError("No retained text for erasure.")
        body.delete()
        FeedbackErasure.objects.create(receipt_id=receipt_pk, command_id=command_id,
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)
        return {"receipt_pk": receipt_pk, "erased": True}
