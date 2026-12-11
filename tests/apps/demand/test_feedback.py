from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, canonical_json
from apps.configuration import services as config
from apps.demand import dependency_graph, feedback, portfolio, portfolio_candidates, releases, strategy, strategic_links, workspace
from apps.demand.models import (DemandItem, FeedbackCohort, FeedbackErasure, FeedbackReceipt,
                               FeedbackText, Issue, ProductComponent, ProductRelease, Repository, Reservation)
from apps.workflows import definitions, services as workflows
from tests.apps.demand.test_strategy import _args
from apps.governance.services import GovernanceConflict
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


def submit(principal, envelope):
    return feedback.submit_fixture(principal=principal, body=canonical_json(envelope))


def test_fixture_replay_scope_and_quotas(sample, monkeypatch, django_user_model):
    owner, envelope = sample
    reporter = feedback.FixtureReporter(envelope["product_id"], uuid4(), "telemetry")
    monkeypatch.setattr(feedback, "REPORTER_DAILY_LIMIT", 2)
    monkeypatch.setattr(feedback, "PRODUCT_DAILY_LIMIT", 3)
    first = submit(reporter, envelope)
    assert submit(reporter, envelope) == first
    assert set(first) == {"receipt_id", "status"}
    with pytest.raises(GovernanceConflict):
        submit(reporter, {**envelope, "severity": "high"})
    for changes in ({"product_id": envelope["product_id"]+1},
                    {"release_id": envelope["release_id"]+1},
                    {"component_id": envelope["component_id"]+1}):
        with pytest.raises(PermissionDenied):
            submit(reporter, {**envelope, **changes})
    for changes in ({"schema_version": True}, {"summary": "raw stack"},
                    {"code": "unknown"}, {"stack": "secret"}, {"observed_at": "2020-01-01T00:00:00Z",
                    "event_id": str(uuid4())}):
        with pytest.raises(ConfigurationError):
            submit(reporter, {**envelope, **changes})
    with pytest.raises(ConfigurationError):
        feedback.submit_fixture(principal=reporter, body='{"a":1,"a":2}')
    with pytest.raises(ConfigurationError):
        feedback.submit_fixture(principal=reporter, body="x"*4097)
    second = {**envelope, "event_id": str(uuid4())}
    submit(reporter, second)
    with pytest.raises(ConfigurationError):
        submit(reporter, {**envelope, "event_id": str(uuid4())})
    other = feedback.FixtureReporter(envelope["product_id"], uuid4(), "telemetry")
    submit(other, {**envelope, "event_id": str(uuid4())})
    with pytest.raises(ConfigurationError):
        submit(other, {**envelope, "event_id": str(uuid4())})
    assert submit(reporter, envelope) == first
    assert FeedbackReceipt.objects.count() == 3 and FeedbackCohort.objects.count() == 1
    assert FeedbackText.objects.count() == 0
    row = feedback.inbox(actor=owner, product_id=envelope["product_id"])["cohorts"][0]
    assert row["count"] == 3 and row["unreviewed_count"] == 3
    nonowner = django_user_model.objects.create_superuser(username="unrelated")
    with pytest.raises(PermissionDenied):
        feedback.inbox(actor=nonowner, product_id=envelope["product_id"])


def test_manual_linked_demand_retention_and_recurrence(sample, monkeypatch):
    owner, envelope = sample
    envelope.update(kind="suggestion", code="usability", summary="Improve the settings screen")
    reporter = feedback.FixtureReporter(envelope["product_id"], uuid4(), "manual")
    for bad in ("Contact user@example.com", "password is abc", "https://example.org", "x"*241):
        with pytest.raises(ConfigurationError):
            submit(reporter, {**envelope, "summary": bad})
    first = submit(reporter, envelope)
    assert submit(reporter, envelope) == first
    cohort = FeedbackCohort.objects.get(kind="suggestion")
    definition = config.create_definition(actor=owner, key="feedback-request",
        document={"schema_version": 1, "kind": "record", "fields": []})
    definition = config.review_draft(actor=owner, definition_id=definition.pk, expected_version=1)
    revision = config.publish_draft(actor=owner, definition_id=definition.pk, expected_version=definition.version)
    record = config.create_record(actor=owner, revision_id=revision.pk, values={}, relations={})
    reservations = Reservation.objects.count()
    args = dict(actor=owner, cohort_id=cohort.pk, expected_number=0, reviewed_through_id=cohort.receipts.get().pk, status="linked", demand_id=None,
        issue_id=None, record_id=record.pk, demand_kind="proposal", reason="Reviewed suggestion", command_id=uuid4())
    result = feedback.triage(**args)
    assert feedback.triage(**args) == result
    assert DemandItem.objects.get(pk=result["demand_id"]).kind == "proposal"
    assert Reservation.objects.count() == reservations
    with pytest.raises(GovernanceConflict):
        feedback.triage(**{**args, "reason": "Different review"})
    with pytest.raises(GovernanceConflict):
        feedback.triage(**{**args, "command_id": uuid4()})
    submit(reporter, {**envelope, "event_id": str(uuid4())})
    item = feedback.inbox(actor=owner, product_id=envelope["product_id"])["cohorts"][0]
    assert item["count"] == 2 and item["unreviewed_count"] == 1
    assert item["triage"]["demand_id"] == result["demand_id"]
    with pytest.raises(GovernanceConflict):
        feedback.triage(**{**args, "expected_number": 1, "record_id": None, "demand_kind": None,
            "demand_id": result["demand_id"], "command_id": uuid4()})
    assert feedback.triage(**args) == result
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
    assert submit(reporter, envelope) == first
    assert feedback.history(actor=owner, cohort_id=cohort.pk)["revisions"] == [result]


def test_error_to_existing_workflow_and_portfolio(sample):
    owner, envelope = sample
    reporter = feedback.FixtureReporter(envelope["product_id"], uuid4(), "telemetry")
    submit(reporter, envelope)
    cohort = FeedbackCohort.objects.get()
    component = ProductComponent.objects.get(pk=envelope["component_id"])
    repo = component.repository
    issue = Issue.objects.create(provider=repo.provider, repository=repo, external_id=501,
        number=501, title="Investigate timeout", state="open", remote_updated_at=timezone.now(),
        observed_at=timezone.now(), payload_digest="a"*64)
    foreign = Repository.objects.create(external_id=702, name="fixture/foreign")
    other_issue = Issue.objects.create(provider=foreign.provider, repository=foreign, external_id=502,
        number=502, title="Unrelated work", state="open", remote_updated_at=timezone.now(),
        observed_at=timezone.now(), payload_digest="b"*64)
    request = DemandItem.objects.get(kind="request")
    draft = definitions.create_definition(actor=owner, key="feedback-flow",
        graph={"schema_version": 1, "subject": {"definition": "deployment-work", "revision": 1},
               "start": "review", "steps": {
                    "review": {"kind": "decision", "edges": {"approve": {"target": "done"}}},
                    "done": {"kind": "terminal", "result": "success"}}})
    draft = definitions.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    revision = definitions.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    started = workflows.start(actor=owner, revision_id=revision.pk, subject_id=request.record_id,
        expected_subject_version=request.record.version, command_id=uuid4())
    workspace.select_workflow(actor=owner, demand_id=request.pk, workflow_id=started.instance_id,
        expected_version=workspace.dashboard(actor=owner)["version"])
    before = workflows.preview_transition(actor=owner, instance_id=started.instance_id, outcome="approve")
    args = dict(actor=owner, cohort_id=cohort.pk, expected_number=0, reviewed_through_id=cohort.receipts.get().pk, status="linked", demand_id=request.pk,
        issue_id=issue.pk, record_id=None, demand_kind=None, reason="Reviewed timeout", command_id=uuid4())
    with pytest.raises(ConfigurationError):
        feedback.triage(**{**args, "issue_id": other_issue.pk})
    result = feedback.triage(**args)
    assert result["demand_id"] == request.pk and result["issue_id"] == issue.pk
    assert request.issue_links.get().issue_id == issue.pk
    assert workflows.preview_transition(actor=owner, instance_id=started.instance_id, outcome="approve") == before
    assert Reservation.objects.count() == 0
    root = strategy.revise(**_args(owner, "feedback-initiative", "initiative"))
    investment = strategy.revise(**_args(owner, "feedback-investment", "investment", root["item_id"]))
    strategy.revise(**_args(owner, "feedback-feature", "feature", investment["item_id"],
                           product_revision_ids=[component.revision_id]))
    strategic_links.replace(actor=owner, key="feedback-feature", revision=1, expected_link_revision=0,
        links=[{"kind": "demand", "target_id": request.pk}], reason="Reviewed feedback demand", command_id=uuid4())
    graph = dependency_graph.capture(actor=owner, expected_number=0, command_id=uuid4(), coverage=[], edges=[])
    policy = {"weights": dict.fromkeys(portfolio.FACTORS, 0), "x_axis": "effort", "y_axis": "value"}
    policy["weights"]["value"] = 100
    revision = portfolio.revise_policy(actor=owner, expected_number=0, command_id=uuid4(), document=policy)
    snapshot = portfolio.capture(actor=owner, expected_number=0, graph_id=graph["snapshot_id"],
        policy_id=revision["policy_id"], command_id=uuid4(), assessments=[])
    candidates = portfolio_candidates.candidates(actor=owner, snapshot_id=snapshot["snapshot_id"])["items"]
    linked = next(row for row in candidates if row["kind"] == "issue" and row["native_id"] == issue.pk)
    assert linked["investment_ids"] == [investment["item_id"]]
    assert linked["action"] == "investigate_or_implement_issue"
    assert Reservation.objects.count() == 0
