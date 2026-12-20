"""Owner Workbench discovery and guided issue handoff, without provider dispatch."""
from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.demand import dependency_graph, github_work, issue_drive_source, issue_drives, portfolio, products, workbench_queue
from apps.demand.models import Drive, DriveAttempt, Issue, IssueDriveSourceRequest, ProductRevision, PullRequest, Repository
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
    inspect_path = reverse("admin:demand-drive-inspect", args=[Drive.objects.get().key])
    dashboard = client.get(reverse("admin:index")).content.decode()
    assert f'href="{inspect_path}">Inspect / Continue</a>' in dashboard
    inspected = client.get(inspect_path)
    assert inspected.status_code == 200 and inspected.context["prompt"]
    assert b'id="drive-launch" href="https://chatgpt.com/"' in inspected.content
    assert b'id="drive-copy" disabled' in inspected.content
    assert b'navigator.clipboard.writeText(prompt.value)' in inspected.content
    assert b'/static/demand/drive.js' not in inspected.content
    assert b"Submit exact operation" not in inspected.content
    story_path = reverse("admin:demand-drive-story", args=[Drive.objects.get().story_id])
    eligible = client.get(story_path)
    assert eligible.context["title"] == "Prepare or review a Drive"
    assert eligible.context["choices"][0]["preview"]["pending_checkpoint"]
    assert f'href="{inspect_path}">Inspect existing handoff</a>' in eligible.content.decode()
    IssueDriveSourceRequest.objects.update(status="closed")
    assert not workbench_queue.overview(actor=owner)["ongoing"]
    blocked = client.get(story_path)
    assert blocked.context["title"] == "Story review — recorded closed issue"
    assert not blocked.context["choices"] and blocked.context["issue_source_status"] == "closed"
    assert b"No launchable Drive is available" in blocked.content
    assert b"Review another GitHub issue" in blocked.content
    assert inspect_path.encode() in blocked.content
    assert b'id="drive-launch"' not in blocked.content
    assert b"Prepare continuation</button>" not in blocked.content
    rejected_story = client.post(story_path, {"arguments": "{}"})
    assert rejected_story.status_code == 409
    assert rejected_story.context["title"] == blocked.context["title"]
    assert inspect_path.encode() in rejected_story.content
    assert DriveAttempt.objects.count() == 1
    # Fresh reopening contradicts the old exact closure. Never promote the
    # already-bound issue into the new-work list or silently drop the Drive.
    now = timezone.now()
    Issue.objects.create(provider=repo.provider, external_id=captured["source"]["id"],
        repository=repo, number=7, title="Reopened", state="open",
        remote_updated_at=now, observed_at=now, payload_digest="a"*64)
    reopened = workbench_queue.overview(actor=owner)
    assert reopened["ongoing"][0]["closure_review"]
    assert not reopened["issues"]
    Issue.objects.update(observed_at=now-timedelta(minutes=10))
    IssueDriveSourceRequest.objects.update(captured_at=now-timedelta(minutes=10))
    projection = workbench_queue.overview(actor=owner)
    assert not projection["ongoing"] and projection["closure_review"][0]["closure_only"]
    assert not projection["issues"]
    assert not workbench_queue.ongoing_page(actor=owner).object_list
    historical = workbench_queue.ongoing_page(actor=owner, closure_review=True)
    assert historical.object_list[0]["drive_id"] == str(Drive.objects.get().key)
    dashboard = client.get(reverse("admin:index")).content.decode()
    assert dashboard.index("Recorded closures needing review") > dashboard.index("Recently updated open issues")
    assert f'href="{inspect_path}">Inspect historical Drive</a>' in dashboard
    reviewed_history = client.get(inspect_path)
    assert b"No current launch prompt is available" in reviewed_history.content
    assert b"Review issue source" in reviewed_history.content
    assert b"Exact issue source status (recorded)" in reviewed_history.content
    assert b"Do not treat this as active work" in reviewed_history.content
    assert b'id="drive-launch"' not in reviewed_history.content
    assert DriveAttempt.objects.count() == 1
    other = django_user_model.objects.create_superuser(username="unrelated-workbench-owner")
    client.force_login(other)
    assert client.get(url).status_code == 403
    csrf = Client(enforce_csrf_checks=True)
    csrf.force_login(owner)
    assert csrf.post(url, {"operation": "lookup", "locator": "arthexis/demo#7"}).status_code == 403


def test_advanced_drive_console_routes_human_to_guided_entry(selected, django_user_model):
    owner, repo = selected
    client = Client()
    client.force_login(owner)
    url = reverse("admin:demand-drive-operations")
    guided = reverse("admin:demand-drive-issue")
    ongoing = reverse("admin:demand-drive-list")
    response = client.get(url)
    assert response.status_code == 200
    assert f'href="{guided}">Review a GitHub issue</a>' in response.content.decode()
    assert f'href="{ongoing}">Inspect ongoing Drives</a>' in response.content.decode()
    assert not response.context["show_advanced"]
    rejected = client.post(url, {"operation": "arthexis_drive_issue_lookup", "arguments": "{}"})
    assert rejected.status_code == 400 and rejected.context["show_advanced"]
    assert b"An issue locator is required" in rejected.content
    assert IssueDriveSourceRequest.objects.count() == DriveAttempt.objects.count() == 0
    queued = client.post(url, {"operation": "arthexis_drive_issue_lookup",
                               "arguments": '{"locator":"arthexis/demo#7"}'})
    assert queued.status_code == 200 and b"pending" in queued.content
    assert IssueDriveSourceRequest.objects.count() == 1 and DriveAttempt.objects.count() == 0
    other = django_user_model.objects.create_superuser(username="unrelated-console-owner")
    client.force_login(other)
    assert client.get(url).status_code == 403


def test_immutable_closed_source_remains_review_only_during_refresh(selected):
    owner, repo = selected
    opened = capture(owner, repo)
    drive = issue_drives.start(actor=owner, locator="arthexis/demo#7",
        source_digest=opened["source_digest"], product_revision_id=None, feature_id=None,
        criteria=["Tests pass"], constraints=[], execution_mode="automatic", command_id=uuid4())
    past = timezone.now()-timedelta(minutes=10)
    IssueDriveSourceRequest.objects.update(requested_at=past, captured_at=past)
    assert capture(owner, repo, state="closed")["status"] == "closed"
    assert not workbench_queue.overview(actor=owner)["ongoing"]
    IssueDriveSourceRequest.objects.update(requested_at=past, captured_at=past)
    assert issue_drive_source.lookup(actor=owner, locator="arthexis/demo#7")["status"] == "pending"
    projection = workbench_queue.overview(actor=owner)
    assert not projection["ongoing"]
    assert projection["closure_total"] == 1 and projection["closure_review"][0]["drive_id"] == drive["drive_id"]
    assert DriveAttempt.objects.count() == 1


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

    def ranked(*, actor, snapshot_id, limit, native_scope):
        assert actor == owner and snapshot_id == snapshot["snapshot_id"] and limit == workbench_queue.LIMIT
        assert set(native_scope["issue"].values_list("pk", flat=True)) == {mandatory.pk, reviewed.pk, unassessed.pk}
        return {"items": [candidate(mandatory, None, True),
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


def _prepare_issue(owner, repo, number, product=None):
    locator = f"{repo.name}#{number}"
    request = issue_drive_source.lookup(actor=owner, locator=locator)
    stamp = timezone.now().isoformat().replace("+00:00", "Z")
    source = {"id": number+1000, "repository_id": repo.external_id, "number": number,
              "title": f"Work {number}", "state": "open", "updated_at": stamp,
              "body": "Complete reviewed work."}
    exact = issue_drive_source.finish(actor=owner, document={
        "request_id": request["request_id"], "id": repo.external_id, "name": repo.name,
        "number": number, "captured_at": stamp, "issue": source})
    issue(repo, number, source["title"], timezone.now(), datetime.fromisoformat(stamp))
    return issue_drives.start(actor=owner, locator=locator, source_digest=exact["source_digest"],
        product_revision_id=product, feature_id=None, criteria=["Tests pass"], constraints=[],
        execution_mode="automatic", command_id=uuid4())


def test_all_ongoing_deduplicate_beyond_primary_limit(selected):
    owner, repo = selected
    products.revise(actor=owner, key="work", expected_revision=0, command_id=uuid4(),
        name="Work", lifecycle="active", metadata={}, components=[{"key": "repo", "repository_id": repo.pk}])
    drives = [_prepare_issue(owner, repo, n)["drive_id"] for n in range(20, 29)]
    projection = workbench_queue.overview(actor=owner)
    assert projection["ongoing_total"] == 9 and len(projection["ongoing"]) == 8
    assert not projection["issues"]
    page = workbench_queue.ongoing_page(actor=owner)
    assert {row["drive_id"] for row in page.object_list} == set(drives)
    client = Client()
    client.force_login(owner)
    assert b"All ongoing Drives (9)" in client.get(reverse("admin:index")).content
    assert b"9 eligible Drives" in client.get(reverse("admin:demand-drive-list")).content


def test_explicit_planned_product_drive_is_ongoing_not_new_discovery(selected):
    owner, repo = selected
    products.revise(actor=owner, key="planned-product", expected_revision=0, command_id=uuid4(),
        name="Planned", lifecycle="planned", metadata={}, components=[{"key": "repo", "repository_id": repo.pk}])
    product = ProductRevision.objects.get(product__key="planned-product")
    drive = _prepare_issue(owner, repo, 11, product.pk)
    projection = workbench_queue.overview(actor=owner)
    assert projection["repository_count"] == 0 and not projection["issues"]
    assert projection["ongoing"][0]["product_lifecycle"] == "planned"
    assert projection["ongoing"][0]["drive_id"] == drive["drive_id"]


def test_exact_imported_ci_status_never_claims_native_admission(selected):
    from apps.demand import release_trains
    from tests.apps.demand.test_release_trains import capture as capture_pull, checks

    owner, repo = selected
    products.revise(actor=owner, key="delivery-product", expected_revision=0, command_id=uuid4(),
        name="Delivery", lifecycle="active", metadata={}, components=[{"key": "repo", "repository_id": repo.pk}])
    component = {"key": "app", "repository": repo.name, "repository_id": repo.external_id,
                 "pull_id": 99, "number": 6, "head": "a"*40, "base": "b"*40, "depends_on": []}
    train = release_trains.declare(actor=owner, command_id=uuid4(), document={
        "schema": 1, "key": "delivery", "issue": {"repository": repo.name, "number": 8},
        "components": [component], "transition": "Verify exact evidence."})
    capture_pull(owner, component)

    def observed():
        return workbench_queue.overview(actor=owner)["pulls"][0]

    assert observed()["ci"] == "unknown"
    for outcome, status in (("pending", "pending"), ("failure", "failed"), ("success", "reported_green")):
        ci = checks(train.manifest)
        ci[0]["checks"][0]["conclusion"] = outcome
        release_trains.inspect(actor=owner, key=train.key, checks=ci)
        assert observed()["ci"] == status
    assert observed()["review_action"] == "Review native merge admission"
    ci = checks(train.manifest)
    ci[0]["captured_at"] = (timezone.now()-timedelta(minutes=6)).isoformat().replace("+00:00", "Z")
    release_trains.inspect(actor=owner, key=train.key, checks=ci)
    assert observed()["ci"] == "stale"
    capture_pull(owner, component, head="c"*40)
    assert observed()["ci"] == "revision_changed"
    ci = checks(train.manifest)
    ci[0]["head"] = ci[0]["checks"][0]["head"] = "c"*40
    release_trains.inspect(actor=owner, key=train.key, checks=ci)
    assert observed()["ci"] == "unknown"  # A moved manifest cannot establish exact green.


def test_real_rank_filters_more_than_twenty_higher_ranked_out_of_scope_rows(selected):
    from apps.demand import portfolio_candidates, product_approval, strategic_links, strategy
    from apps.demand.models import StrategicRevision
    from tests.apps.demand.test_strategy import _args

    owner, repo = selected
    products.revise(actor=owner, key="active-ranked", expected_revision=0, command_id=uuid4(),
        name="Active ranked", lifecycle="active", metadata={}, components=[{"key": "repo", "repository_id": repo.pk}])
    other = Repository.objects.create(external_id=999, name="fixture/other")
    now = timezone.now()
    excluded = [Issue.objects.create(provider=other.provider, external_id=2000+n,
        repository=other, number=n, title=f"Excluded {n}", state="open", observed_at=now,
        remote_updated_at=now, payload_digest="a"*64) for n in range(1, 26)]
    native = {"id": 9876, "repository_id": repo.external_id, "number": 50,
              "title": "Reviewed in scope", "state": "open", "updated_at": now.isoformat().replace("+00:00", "Z")}
    def fulfill(refresh_id=None):
        github_work.reconcile(actor=owner, repository_id=repo.external_id, document={
            "id": repo.external_id, "name": repo.name, "captured_at": timezone.now().isoformat(),
            "issues": [native], "refresh_id": refresh_id, "pulls": []})
    fulfill()
    included = Issue.objects.get(repository=repo, number=50)

    root = strategy.revise(**_args(owner, "root", "initiative"))
    assessments = []
    for key, mandatory, value, rows in (("excluded", True, 100, excluded), ("included", False, 70, [included])):
        investment = strategy.revise(**_args(owner, key, "investment", root["item_id"]))
        feature = key+"-feature"
        strategy.revise(**_args(owner, feature, "feature", investment["item_id"]))
        links = [{"kind": "issue", "target_id": row.pk} for row in rows]
        args = dict(key=feature, revision=1, expected_link_revision=0,
                    links=links, reason="Reviewed work", command_id=str(uuid4()))
        if mandatory:
            strategic_links.replace(actor=owner, **{**args, "command_id": uuid4()})
        else:
            operation = "arthexis_strategy_links_replace"
            with pytest.raises(github_work.WorkRefreshPending):
                product_approval.preview(actor=owner, operation=operation, arguments=args)
            fulfill(github_work.scope(actor=owner, repository_id=repo.external_id)["refresh_id"])
            preview = product_approval.preview(actor=owner, operation=operation, arguments=args)
            approval = product_approval.approve(actor=owner, operation=operation, arguments=args,
                expected_digest=preview["approval_digest"])
            with pytest.raises(github_work.WorkRefreshPending):
                product_approval.execute(actor=owner, operation=operation, arguments=args, approval_id=approval)
            fulfill(github_work.scope(actor=owner, repository_id=repo.external_id)["refresh_id"])
            product_approval.execute(actor=owner, operation=operation, arguments=args, approval_id=approval)
        factors = dict.fromkeys(portfolio.FACTORS)
        factors["value"] = value
        assessments.append({"revision_id": StrategicRevision.objects.get(item_id=investment["item_id"]).pk,
                            "factors": factors, "mandatory": mandatory, "reason": "Reviewed"})

    graph = dependency_graph.capture(actor=owner, expected_number=0, command_id=uuid4(),
                                     coverage=[], edges=[])
    document = {"weights": dict.fromkeys(portfolio.FACTORS, 0), "x_axis": "effort", "y_axis": "value"}
    document["weights"]["value"] = 100
    policy = portfolio.revise_policy(actor=owner, expected_number=0, command_id=uuid4(), document=document)
    snapshot = portfolio.capture(actor=owner, expected_number=0, graph_id=graph["snapshot_id"],
        policy_id=policy["policy_id"], command_id=uuid4(), assessments=assessments)
    unfiltered = portfolio_candidates.candidates(actor=owner, snapshot_id=snapshot["snapshot_id"], limit=20)
    assert len(unfiltered["items"]) == 20 and all(item["mandatory"] for item in unfiltered["items"])
    projection = workbench_queue.overview(actor=owner)
    assert [(row["number"], row["score_bp"]) for row in projection["priority"]] == [(50, 7000)]
    assert not projection["issues"]
