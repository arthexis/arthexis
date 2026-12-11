from datetime import timedelta
from uuid import uuid4

import pytest
from django.utils import timezone

from apps.demand import dependency_graph, portfolio, portfolio_candidates, portfolio_effort
from apps.demand.models import Issue, Repository
from tests.apps.demand.test_changes import observe, payload, setup

pytestmark = pytest.mark.django_db


def test_sealed_pull_evidence_and_later_observation(setup):
    owner, _, _ = setup
    good = observe(owner, payload(state="open"))
    bad_payload = payload(repo=22, external_id=102, state="open")
    bad_payload["checks"][0]["conclusion"] = "failure"
    bad = observe(owner, bad_payload)
    graph = dependency_graph.capture(actor=owner, expected_number=0, command_id=uuid4(), coverage=[], edges=[])
    policy = {"weights": dict.fromkeys(portfolio.FACTORS, 0), "x_axis": "effort", "y_axis": "value"}
    policy["weights"]["value"] = 100
    p = portfolio.revise_policy(actor=owner, expected_number=0, command_id=uuid4(), document=policy)
    snap = portfolio.capture(actor=owner, expected_number=0, graph_id=graph["snapshot_id"],
        policy_id=p["policy_id"], command_id=uuid4(), assessments=[])
    args = dict(actor=owner, snapshot_id=snap["snapshot_id"])
    first = portfolio_candidates.candidates(**args)
    items = {row["native_id"]: row for row in first["items"]}
    assert items[good.pull_id]["action"] == "review_pull"
    assert items[good.pull_id]["pull_evidence"]["status"] == "checks_and_reviews_satisfied"
    assert items[good.pull_id]["pull_evidence"]["digest"] == good.digest
    assert items[bad.pull_id]["action"] == "unblock"
    assert "required-check:ci" in items[bad.pull_id]["pull_evidence"]["blockers"]
    observe(owner, payload(state="open", head="d"*40, stamp=timezone.now()))
    assert portfolio_candidates.candidates(**args) == first


def test_stale_and_incomplete_pull_evidence(setup):
    owner, _, _ = setup
    stale = observe(owner, payload(state="open", stamp=timezone.now()-timedelta(minutes=20)))
    incomplete = payload(repo=22, external_id=102, state="open")
    incomplete["complete"] = False
    other = observe(owner, incomplete)
    graph = dependency_graph.capture(actor=owner, expected_number=0, command_id=uuid4(), coverage=[], edges=[])
    policy = {"weights": dict.fromkeys(portfolio.FACTORS, 0), "x_axis": "effort", "y_axis": "value"}
    policy["weights"]["value"] = 100
    p = portfolio.revise_policy(actor=owner, expected_number=0, command_id=uuid4(), document=policy)
    snap = portfolio.capture(actor=owner, expected_number=0, graph_id=graph["snapshot_id"],
        policy_id=p["policy_id"], command_id=uuid4(), assessments=[])
    rows = {row["native_id"]: row for row in portfolio_candidates.candidates(actor=owner,
        snapshot_id=snap["snapshot_id"])["items"]}
    assert rows[stale.pull_id]["action"] == "investigate"
    assert rows[stale.pull_id]["pull_evidence"]["status"] == "stale"
    assert rows[other.pull_id]["action"] == "unblock"
    assert "incomplete" in rows[other.pull_id]["pull_evidence"]["blockers"]


def test_stale_issue_owner_estimate_does_not_imply_readiness(setup):
    owner, _, _ = setup
    repo = Repository.objects.get(external_id=11)
    issue = Issue.objects.create(provider=repo.provider, external_id=808, repository=repo,
        number=808, title="Stale issue", state="open", remote_updated_at=timezone.now(),
        observed_at=timezone.now()-timedelta(minutes=20), payload_digest="a"*64)
    graph = dependency_graph.capture(actor=owner, expected_number=0, command_id=uuid4(), coverage=[], edges=[])
    policy = {"weights": dict.fromkeys(portfolio.FACTORS, 0), "x_axis": "effort", "y_axis": "value"}
    policy["weights"]["value"] = 100
    p = portfolio.revise_policy(actor=owner, expected_number=0, command_id=uuid4(), document=policy)
    snap = portfolio.capture(actor=owner, expected_number=0, graph_id=graph["snapshot_id"],
        policy_id=p["policy_id"], command_id=uuid4(), assessments=[])
    estimate = portfolio_effort.revise(actor=owner, snapshot_id=snap["snapshot_id"], kind="issue",
        native_id=issue.pk, expected_number=0, effort_minutes=60, readiness="ready",
        reason="Planning only", command_id=uuid4())
    candidate = portfolio_candidates.candidates(actor=owner, snapshot_id=snap["snapshot_id"],
        through_id=estimate["estimate_id"])["items"][0]
    assert candidate["readiness"] == "ready"
    assert candidate["issue_evidence"] == "stale"
    assert candidate["action"] == "investigate"


def test_merge_review_requires_explicit_sealed_native_evidence(setup):
    owner, _, _ = setup
    ready = observe(owner, {**payload(state="open"), "draft": False, "mergeability": "mergeable"})
    draft = observe(owner, {**payload(repo=22, external_id=102, state="open"),
                           "draft": True, "mergeability": "mergeable"})
    conflict = observe(owner, {**payload(repo=22, external_id=103, state="open"),
                              "number": 104, "draft": False, "mergeability": "conflicting"})
    graph = dependency_graph.capture(actor=owner, expected_number=0, command_id=uuid4(), coverage=[], edges=[])
    policy = {"weights": dict.fromkeys(portfolio.FACTORS, 0), "x_axis": "effort", "y_axis": "value"}
    policy["weights"]["value"] = 100
    p = portfolio.revise_policy(actor=owner, expected_number=0, command_id=uuid4(), document=policy)
    snap = portfolio.capture(actor=owner, expected_number=0, graph_id=graph["snapshot_id"],
        policy_id=p["policy_id"], command_id=uuid4(), assessments=[])
    rows = {row["native_id"]: row for row in portfolio_candidates.candidates(actor=owner,
        snapshot_id=snap["snapshot_id"])["items"]}
    assert rows[ready.pull_id]["action"] == "review_merge"
    assert rows[ready.pull_id]["pull_evidence"]["status"] == "merge_review_candidate"
    assert rows[draft.pull_id]["action"] == "unblock"
    assert "native-draft" in rows[draft.pull_id]["pull_evidence"]["blockers"]
    assert "native-conflict" in rows[conflict.pull_id]["pull_evidence"]["blockers"]
    assert all(row["action"] != "merge" for row in rows.values())
