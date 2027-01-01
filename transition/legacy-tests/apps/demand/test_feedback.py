from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration import services as config
from apps.configuration.codec import digest
from apps.demand import feedback, releases, services
from apps.demand.models import (FeedbackCohort, FeedbackErasure, FeedbackReceipt,
                                FeedbackText, FeedbackTriage, ProductRelease)
from tests.apps.demand.test_releases import _release
from tests.apps.deployments.test_plans import setup

pytestmark = pytest.mark.django_db


@pytest.fixture
def sample(setup):
    command, _ = _release(setup)
    owner = command["actor"]
    result = releases.declare(**command)
    release = ProductRelease.objects.get(pk=result["release_id"])
    envelope = {"schema_version": 1, "product_id": release.product_id, "release_id": release.pk,
        "component_id": release.revision.components.get().pk, "event_id": str(uuid4()),
        "kind": "error", "code": "timeout", "severity": "normal",
        "observed_at": timezone.now().isoformat().replace("+00:00", "Z"), "summary": ""}
    return owner, envelope


def archived_receipt(envelope):
    scope = {k: envelope[k] for k in ("product_id", "release_id", "component_id", "kind", "code")}
    cohort, _ = FeedbackCohort.objects.get_or_create(fingerprint=digest(scope), defaults=scope)
    row = FeedbackReceipt.objects.create(cohort=cohort, product_id=cohort.product_id,
        reporter_digest=digest({}), event_id=envelope["event_id"], receipt_id=uuid4(),
        request_digest=digest(envelope), severity=envelope["severity"], observed_at=timezone.now())
    FeedbackText.objects.create(receipt=row, summary=envelope["summary"],
                                expires_at=timezone.now()+timedelta(days=30))
    return row


def test_archived_feedback_retention_and_recurrence(sample, monkeypatch, django_user_model):
    owner, envelope = sample
    envelope.update(kind="suggestion", code="usability", summary="Improve the settings screen")
    first = archived_receipt(envelope)
    cohort = first.cohort
    definition = config.create_definition(actor=owner, key="feedback-request",
        document={"schema_version": 1, "kind": "record", "fields": []})
    definition = config.review_draft(actor=owner, definition_id=definition.pk, expected_version=1)
    revision = config.publish_draft(actor=owner, definition_id=definition.pk, expected_version=definition.version)
    record = config.create_record(actor=owner, revision_id=revision.pk, values={}, relations={})
    demand = services.create_demand(actor=owner, record_id=record.pk, kind="proposal")
    FeedbackTriage.objects.create(cohort=cohort, number=1, status="linked", reviewed_through_id=first.pk,
        demand=demand, reason="Reviewed", command_id=uuid4(), request_digest=digest({}), actor=owner, owner_epoch=1)
    archived_receipt({**envelope, "event_id": str(uuid4())})
    other = django_user_model.objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        feedback.erase_text(actor=other, receipt_pk=first.pk, command_id=uuid4())
    item = feedback.inbox(actor=owner, product_id=envelope["product_id"])["cohorts"][0]
    assert item["count"] == 2 and item["unreviewed_count"] == 1
    result = item["triage"]
    assert result["demand_id"] == demand.pk
    rows = feedback.receipts(actor=owner, cohort_id=cohort.pk, limit=1)
    assert rows["receipts"][0]["summary"] == envelope["summary"] and rows["next_cursor"]
    receipt_pk = rows["receipts"][0]["id"]
    erase = dict(actor=owner, receipt_pk=receipt_pk, command_id=uuid4())
    other_pk = cohort.receipts.order_by("-pk").first().pk
    assert feedback.erase_text(actor=owner, receipt_pk=other_pk, command_id=uuid4())["erased"]
    now = timezone.now()
    monkeypatch.setattr(timezone, "now", lambda: now+timedelta(days=31))
    assert feedback.receipts(actor=owner, cohort_id=cohort.pk)["receipts"][0]["summary"] is None
    assert feedback.erase_text(**erase) == feedback.erase_text(**erase)
    assert FeedbackErasure.objects.count() == 2 and FeedbackReceipt.objects.count() == 2
    assert FeedbackText.objects.count() == 0
    assert feedback.history(actor=owner, cohort_id=cohort.pk)["revisions"] == [result]
