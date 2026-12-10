"""Fixture-only issue intake and local demand reconciliation."""

import hashlib
import hmac
from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration import services as config
from apps.configuration.codec import ConfigurationError, canonical_json
from apps.demand import services
from apps.demand.fixture_provider import FixtureSource, Page
from apps.demand.models import DemandItem, Issue, IssueLink, Observation, Repository, WebhookDelivery
from apps.events.models import EventEnvelope
from apps.governance.services import bootstrap_owner
from apps.workflows.models import WorkflowInstance

pytestmark = pytest.mark.django_db
KEY = b"test-fixture-key-not-a-real-provider-secret"
STAMP = "2026-01-01T00:00:00Z"
NEWER = "2026-01-02T00:00:00Z"


@pytest.fixture
def owner(django_user_model):
    actor = django_user_model.objects.create_superuser(username="demand-owner")
    bootstrap_owner(actor=actor)
    services.register_repository(actor=actor, external_id=11, name="example/first")
    return actor


def payload(issue_id=100, repository_id=11, *, stamp=STAMP, title="Example", state="open", number=1):
    return {"id": issue_id, "repository_id": repository_id, "number": number,
            "title": title, "state": state, "updated_at": stamp}


def signed(issue, delivery_id=None):
    body = canonical_json({"delivery_id": str(delivery_id or uuid4()), "issue": issue}).encode()
    return {"body": body, "signature": "sha256=" + hmac.new(KEY, body, hashlib.sha256).hexdigest(),
            "fixture_key": KEY}


def webhook(owner, issue, delivery_id=None):
    return services.ingest_webhook(actor=owner, **signed(issue, delivery_id))


def poll(owner, *pages, repo=11, name="example/first", max_pages=8):
    version = Repository.objects.get(external_id=repo).version
    return services.poll(actor=owner, external_id=repo, expected_version=version,
                         source=FixtureSource(repo, name, pages), max_pages=max_pages)


def test_signed_inbox_duplicate_conflict_and_older_delivery(owner):
    key = uuid4()
    first = signed(payload(), key)
    receipt = services.ingest_webhook(actor=owner, **first)
    assert services.ingest_webhook(actor=owner, **first).pk == receipt.pk
    assert WebhookDelivery.objects.count() == Observation.objects.count() == 1
    with pytest.raises(services.DemandConflict):
        webhook(owner, payload(title="Different"), key)
    for bad in ("sha256=" + "0" * 64, "sha256=" + "é" * 64):
        with pytest.raises(ConfigurationError):
            services.ingest_webhook(actor=owner, **{**first, "signature": bad})
    webhook(owner, payload(stamp=NEWER, state="closed"))
    assert webhook(owner, payload()).observation.result == "older"
    issue = Issue.objects.get(external_id=100)
    assert issue.state == "closed"
    assert WebhookDelivery.objects.count() == 3
    assert EventEnvelope.objects.filter(event_type="demand.issue.observed").count() == 3


def test_equal_revision_conflict_preserves_projection(owner):
    webhook(owner, payload())
    assert webhook(owner, payload(title="Conflict")).observation.result == "conflict"
    assert webhook(owner, payload()).observation.result == "conflict"
    issue = Issue.objects.get()
    assert issue.title == "Example" and issue.conflict
    webhook(owner, payload(stamp=NEWER, title="Accepted"))
    issue.refresh_from_db()
    assert not issue.conflict and issue.title == "Accepted"


def test_bounded_pagination_rate_limit_and_absence_are_not_closure(owner):
    one, two = payload(), payload(101, number=2)
    full = poll(owner, Page((one,), next_cursor=1), Page((two,)))
    assert full.status == "complete" and full.pages == 2 and full.observed == 2
    current = services.inspect_repository(actor=owner, external_id=11, limit=1)
    assert not current["issues"][0]["stale"] and current["next_cursor"]
    rest = services.inspect_repository(actor=owner, external_id=11, after_id=current["next_cursor"])
    assert len(rest["issues"]) == 1 and not rest["issues"][0]["stale"]
    partial = poll(owner, Page((one,), next_cursor=1), Page((two,)), max_pages=1)
    assert partial.status == "incomplete" and partial.next_cursor == 1
    limited = poll(owner, Page((one,), next_cursor=1), Page((), "rate_limited"))
    assert limited.status == "rate_limited" and limited.observed == 1
    assert all(i["stale"] for i in services.inspect_repository(actor=owner, external_id=11)["issues"])
    unavailable = poll(owner, Page((), "unavailable"))
    assert unavailable.status == "unavailable"
    poll(owner, Page((one,)))
    issues = services.inspect_repository(actor=owner, external_id=11)["issues"]
    assert {i["external_id"]: i["stale"] for i in issues} == {100: False, 101: True}
    assert Issue.objects.count() == 2
    assert not Issue.objects.filter(state="closed").exists()


def test_rename_transfer_and_scope_revocation(owner):
    poll(owner, Page((payload(),)), name="renamed/first")
    issue = Issue.objects.get()
    assert issue.repository.name == "renamed/first"
    with pytest.raises(services.DemandConflict):
        webhook(owner, payload(repository_id=22, stamp=NEWER))
    services.register_repository(actor=owner, external_id=22, name="other/second")
    moved = webhook(owner, payload(repository_id=22, stamp=NEWER, number=9))
    issue.refresh_from_db()
    assert moved.observation.issue_id == issue.pk
    assert issue.repository.external_id == 22 and issue.number == 9
    assert webhook(owner, payload()).observation.result == "older"
    issue.refresh_from_db()
    assert issue.repository.external_id == 22
    services.disable_repository(actor=owner, external_id=22, expected_version=1)
    with pytest.raises(services.DemandConflict):
        webhook(owner, payload(repository_id=22, stamp=NEWER))
    assert services.inspect_repository(actor=owner, external_id=22)["issues"][0]["stale"]
    assert Issue.objects.count() == 1


def test_local_proposals_and_requests_are_independent_many_to_many(owner):
    doc = {"schema_version": 1, "kind": "record", "fields": [{"id": "title", "type": "string"}]}
    draft = config.create_definition(actor=owner, key="demand", document=doc)
    draft = config.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    revision = config.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    items = []
    for kind in ("proposal", "request"):
        record = config.create_record(actor=owner, revision_id=revision.pk,
                                      values={"title": kind}, relations={})
        items.append(services.create_demand(actor=owner, record_id=record.pk, kind=kind))
    one = webhook(owner, payload()).observation.issue
    two = webhook(owner, payload(101, number=2)).observation.issue
    for item in items:
        for issue in (one, two):
            link = services.link_issue(actor=owner, demand_id=item.pk, issue_id=issue.pk)
            assert services.link_issue(actor=owner, demand_id=item.pk, issue_id=issue.pk).pk == link.pk
    webhook(owner, payload(stamp=NEWER, state="closed"))
    assert IssueLink.objects.count() == 4
    assert DemandItem.objects.count() == 2
    assert not WorkflowInstance.objects.exists()
    for item in items:
        item.record.refresh_from_db()
        assert item.record.values == {"title": item.kind}
        assert item.record.version == 1
        assert len(services.inspect_demand(actor=owner, demand_id=item.pk)["links"]) == 2


def test_owner_gate_stale_version_and_invalid_payload_rollback(owner, django_user_model):
    delegate = django_user_model.objects.create_user(username="delegate")
    with pytest.raises(PermissionDenied):
        services.inspect_repository(actor=delegate, external_id=11)
    with pytest.raises(PermissionDenied):
        services.ingest_webhook(actor=delegate, **signed(payload()))
    with pytest.raises(ConfigurationError):
        poll(owner, Page((payload(), payload(101, repository_id=99))))
    assert not Issue.objects.exists()
    assert not Observation.objects.exists()
    assert Repository.objects.get(external_id=11).version == 1
    poll(owner, Page((payload(),)))
    with pytest.raises(services.DemandConflict):
        services.poll(actor=owner, external_id=11, expected_version=1,
                      source=FixtureSource(11, "example/first", (Page(()),)))


def test_freshness_expiry_and_transactional_event_failure(owner, monkeypatch):
    poll(owner, Page((payload(),)))
    now = timezone.now()
    with monkeypatch.context() as patch:
        patch.setattr(timezone, "now", lambda: now + timedelta(minutes=16))
        assert services.inspect_repository(actor=owner, external_id=11)["issues"][0]["stale"]

    def fail(**kwargs):
        raise RuntimeError("event store unavailable")

    monkeypatch.setattr(services, "publish", fail)
    with pytest.raises(RuntimeError):
        webhook(owner, payload(stamp=NEWER, state="closed"))
    assert Issue.objects.get().state == "open"
    assert not WebhookDelivery.objects.exists()
    assert Observation.objects.count() == 1


def test_poll_duplicates_and_older_snapshots_cannot_claim_completeness(owner):
    one = payload()
    receipt = poll(owner, Page((one,), next_cursor=1), Page((one,)))
    assert receipt.status == "conflict"
    webhook(owner, payload(stamp=NEWER, state="closed"))
    receipt = poll(owner, Page((one,)))
    assert receipt.status == "conflict"
    assert Issue.objects.get().state == "closed"


def test_duplicate_webhook_does_not_refresh_poll_observation(owner, monkeypatch):
    poll(owner, Page((payload(),)))
    original = Issue.objects.get().observed_at
    now = timezone.now()
    with monkeypatch.context() as patch:
        patch.setattr(timezone, "now", lambda: now + timedelta(minutes=16))
        webhook(owner, payload())
        assert Issue.objects.get().observed_at == original
        assert services.inspect_repository(actor=owner, external_id=11)["issues"][0]["stale"]


def test_repository_number_collision_rejected_atomically(owner):
    webhook(owner, payload())
    with pytest.raises(services.DemandConflict):
        webhook(owner, payload(101))
    assert Issue.objects.count() == WebhookDelivery.objects.count() == 1
