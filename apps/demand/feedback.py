"""Owner access to archived feedback and retained text erasure."""

from uuid import UUID

from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.governance.services import GovernanceConflict, local_operation

from .models import FeedbackCohort, FeedbackErasure, FeedbackText
from .products import _int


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
