"""Owner Workbench discovery and guided issue handoff, without provider dispatch."""
from datetime import timedelta
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.demand import dependency_graph, portfolio, products, workbench_queue
from apps.demand.models import Drive, DriveAttempt, Issue, IssueDriveSourceRequest, PullRequest, Repository
from tests.apps.demand.test_issue_drives import capture, selected

pytestmark = pytest.mark.django_db


def issue(repo, number, title, observed, updated):
    return Issue.objects.create(provider="github-inventory-v1", external_id=number+1000,
        repository=repo, number=number, title=title, state="open",
        remote_updated_at=updated, observed_at=observed, payload_digest="a"*64)


def test_workbench_current_scope_precedes_capacity(selected):
    owner, repo = selected
    now = timezone.now()
    other = Repository.objects.create(provider="github-inventory-v1", external_id=44,
        name="arthexis/dormant", enabled=False, status="inventory-only")
    issue(other, 1, "Unmapped inventory", now, now)
    issue(repo, 2, "Old stale request", now-timedelta(days=2), now-timedelta(days=2))
    issue(repo, 3, "Recently updated priority not assessed", now, now)
    issue(repo, 4, "Dormant request", now, now-timedelta(days=60))
    products.revise(actor=owner, key="development", expected_revision=0, command_id=uuid4(),
        name="Development", lifecycle="active", metadata={},
        components=[{"key": "repo", "repository_id": repo.pk}])
    PullRequest.objects.create(repository=repo, external_id=100, number=6,
        live_observed_at=now, live_projection={"id": 100, "number": 6,
            "state": "open", "head": "a"*40, "base": "b"*40, "updated_at": now.isoformat()})
    work = workbench_queue.overview(actor=owner)
    assert [row["number"] for row in work["issues"]] == [3]
    assert [row["number"] for row in work["pulls"]] == [6]
    assert work["repository_count"] == 1
    assert not work["priority"] and "No reviewed" in work["priority_status"]
    client = Client()
    client.force_login(owner)
    for route in ("admin:index", "admin:demand-workspace"):
        response = client.get(reverse(route))
        assert response.status_code == 200
        content = response.content.decode()
        assert content.index('id="work-ongoing"') < content.index("<summary>Capacity")
        assert "Recently updated priority not assessed" in content
        assert "Old stale request" not in content
        assert "Unmapped inventory" not in content
        assert "Review issue / Drive in Chat" in content
    assert IssueDriveSourceRequest.objects.count() == DriveAttempt.objects.count() == 0


def test_guided_issue_review_prepares_existing_drive_and_preserves_history(selected, django_user_model):
    owner, repo = selected
    client = Client()
    client.force_login(owner)
    url = reverse("admin:demand-drive-issue")
    response = client.get(url, {"locator": "arthexis/demo#7"})
    assert response.status_code == 200
    assert IssueDriveSourceRequest.objects.count() == 0
    queued = client.post(url, {"operation": "lookup", "locator": "arthexis/demo#7"}, follow=True)
    assert queued.status_code == 200 and queued.context["source_status"] == "pending"
    assert DriveAttempt.objects.count() == 0
    captured = capture(owner, repo)
    reviewed = client.get(url, {"locator": "arthexis/demo#7"})
    assert reviewed.context["preview"]["source_digest"] == captured["source_digest"]
    assert reviewed.context["body_admitted"]
    args = {"operation": "start", "locator": "arthexis/demo#7",
            "source_digest": captured["source_digest"], "command_id": str(uuid4()),
            "criteria": "Tests pass", "constraints": "No bypass"}
    rejected = client.post(url, {**args, "source_digest": "0"*64})
    assert rejected.status_code == 409 and DriveAttempt.objects.count() == 0
    prepared = client.post(url, args, follow=True)
    assert prepared.status_code == 200
    assert b"Drive in Chat" in prepared.content
    assert prepared.context["prompt"]
    assert DriveAttempt.objects.count() == 1
    reviewed_again = client.get(url, {"locator": "arthexis/demo#7"})
    assert reviewed_again.context["existing_drive_id"] == Drive.objects.get().key
    assert b"Inspect / Continue existing Drive" in reviewed_again.content
    assert client.post(url, args, follow=True).context["result"]["sequence"] == 1
    work = workbench_queue.overview(actor=owner)
    assert len(work["ongoing"]) == 1
    assert work["ongoing"][0]["drive_id"] == str(Drive.objects.get().key)
    assert work["ongoing"][0]["chat_status"] == "unknown"
    assert work["ongoing"][0]["context_current"]
    IssueDriveSourceRequest.objects.update(status="closed")
    assert not workbench_queue.overview(actor=owner)["ongoing"]
    assert DriveAttempt.objects.count() == 1
    other = django_user_model.objects.create_superuser(username="unrelated-workbench-owner")
    client.force_login(other)
    assert client.get(url).status_code == 403
    csrf = Client(enforce_csrf_checks=True)
    csrf.force_login(owner)
    assert csrf.post(url, {"operation": "lookup", "locator": "arthexis/demo#7"}).status_code == 403


def test_reviewed_suggestions_keep_policy_order_and_filter_stale_work(selected, monkeypatch):
    owner, repo = selected
    now = timezone.now()
    products.revise(actor=owner, key="priority-product", expected_revision=0, command_id=uuid4(),
        name="Priority product", lifecycle="active", metadata={},
        components=[{"key": "repo", "repository_id": repo.pk}])
    mandatory = issue(repo, 10, "Mandatory", now, now)
    reviewed = issue(repo, 11, "Reviewed", now, now)
    unassessed = issue(repo, 12, "Not assessed", now, now)
    stale = issue(repo, 13, "Stale", now-timedelta(days=2), now-timedelta(days=2))
    graph = dependency_graph.capture(actor=owner, expected_number=0, command_id=uuid4(),
                                      coverage=[], edges=[])
    document = {"weights": dict.fromkeys(portfolio.FACTORS, 0), "x_axis": "effort", "y_axis": "value"}
    document["weights"]["value"] = 100
    policy = portfolio.revise_policy(actor=owner, expected_number=0, command_id=uuid4(), document=document)
    snapshot = portfolio.capture(actor=owner, expected_number=0, graph_id=graph["snapshot_id"],
        policy_id=policy["policy_id"], command_id=uuid4(), assessments=[])

    def candidate(row, score, required):
        return {"kind": "issue", "native_id": row.pk, "repository_id": repo.pk,
                "mandatory": required, "score_bp": score, "action": "investigate"}

    def ranked(*, actor, snapshot_id, limit):
        assert actor == owner and snapshot_id == snapshot["snapshot_id"] and limit == 20
        return {"items": [candidate(stale, 9999, True), candidate(mandatory, None, True),
                          candidate(reviewed, 8000, False), candidate(unassessed, None, False)]}

    # The existing portfolio service owns rank calculation. Verify the dashboard
    # respects its ordering, native scope and current-policy/assessment boundary.
    monkeypatch.setattr(workbench_queue.portfolio_candidates, "candidates", ranked)
    work = workbench_queue.overview(actor=owner)
    assert [item["number"] for item in work["priority"]] == [10, 11]
    assert [item["number"] for item in work["issues"]] == [12]
    portfolio.revise_policy(actor=owner, expected_number=1, command_id=uuid4(),
        document={**document, "weights": {**document["weights"], "value": 90, "effort": 10}})
    assert not workbench_queue.overview(actor=owner)["priority"]
