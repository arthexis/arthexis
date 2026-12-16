from datetime import timedelta

import pytest
from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.demand import github_work
from apps.demand.models import Observation, Repository, RepositoryWorkCache
from apps.governance.services import bootstrap_owner

pytestmark = pytest.mark.django_db


@pytest.fixture
def work(django_user_model):
    owner = django_user_model.objects.create_superuser(username="work-owner")
    bootstrap_owner(actor=owner)
    repo = Repository.objects.create(provider="github-inventory-v1", external_id=101,
        name="arthexis/disposable", enabled=False, status="inventory-only")
    return owner, repo


def row(state, age):
    stamp = (timezone.now() - timedelta(seconds=age)).replace(microsecond=0)
    return {"id": 501, "repository_id": 101, "number": 1, "title": "Work",
            "state": state, "updated_at": stamp.isoformat().replace("+00:00", "Z")}


def snapshot(repo, rows, pulls=None):
    return {"id": repo.external_id, "name": repo.name, "captured_at": timezone.now().isoformat(),
            "issues": rows, "pulls": pulls or [], "refresh_id": None}


def apply(work, rows, pulls=None):
    owner, repo = work
    return github_work.reconcile(actor=owner, repository_id=repo.external_id,
        document=snapshot(repo, rows, pulls))


def test_close_and_reopen_preserve_observations(work):
    owner, repo = work
    opened = row("open", 60)
    closed = row("closed", 30)
    reopened = row("open", 10)
    assert apply(work, [opened])["created"] == 1
    assert github_work.scope(actor=owner, repository_id=101)["tracked"] == [{"id": 501, "number": 1}]
    assert apply(work, [closed])["changed"] == 1
    assert apply(work, [closed])["changed"] == 0
    assert Observation.objects.count() == 2
    assert github_work.scope(actor=owner, repository_id=101)["tracked"] == []
    assert apply(work, [reopened])["open_issues"] == 1
    assert list(Observation.objects.order_by("pk").values_list("payload", flat=True)) == [
        opened, closed, reopened]


def test_never_infer_closed_from_absence(work):
    apply(work, [row("open", 60)])
    with pytest.raises(ConfigurationError, match="Missing explicit"):
        apply(work, [])
    assert Observation.objects.count() == 1


def test_older_state_cannot_overwrite(work):
    apply(work, [row("open", 30)])
    with pytest.raises(ConfigurationError, match="revision conflict"):
        apply(work, [row("closed", 60)])


def pull(number=2, head="a"*40):
    return {"id": 999, "number": number, "state": "open", "head": head, "base": "b"*40,
            "updated_at": row("open", 20)["updated_at"]}


def test_reject_duplicate_work_number(work):
    with pytest.raises(ConfigurationError, match="pull identity"):
        apply(work, [row("open", 30)], [pull(number=1)])
    assert Observation.objects.count() == 0


def test_open_pull_membership_is_returned(work):
    item = pull()
    assert apply(work, [], [item])["open_pulls"] == 1
    _, repo = work
    cache = github_work.require_current(repo)
    assert cache.open_pulls == [item]
    changed = {**item, "head": "c"*40}
    apply(work, [], [changed])
    assert github_work.require_current(repo).membership_digest != cache.membership_digest
    assert RepositoryWorkCache.objects.count() == 1
    with pytest.raises(ConfigurationError, match="Missing explicit observation of tracked pull"):
        apply(work, [])
    apply(work, [], [{**changed, "state": "closed", "updated_at": row("closed", 1)["updated_at"]}])
    assert RepositoryWorkCache.objects.count() == 1
    assert github_work.require_current(repo).open_pulls == []


def test_requested_refresh_is_bound_and_coalesces(work):
    owner, repo = work
    request = github_work.request_refresh(actor=owner, repository_id=repo.pk)
    assert github_work.request_refresh(actor=owner, repository_id=repo.pk) == request
    assert github_work.pending_refresh(actor=owner) == [101]
    with pytest.raises(ConfigurationError, match="request changed"):
        apply(work, [])
    payload = snapshot(repo, [])
    payload["refresh_id"] = request
    github_work.reconcile(actor=owner, repository_id=101, document=payload)
    assert github_work.pending_refresh(actor=owner) == []
    assert github_work.require_current(repo, refresh_id=request)
    assert github_work.request_refresh(actor=owner, repository_id=repo.pk) != request
    with pytest.raises(ConfigurationError, match="Fresh scoped"):
        github_work.require_current(repo)


def test_strategy_write_requires_separate_preview_and_dispatch_refresh(work):
    from uuid import uuid4

    from apps.demand import product_approval, strategy
    from apps.demand.models import Issue, StrategicLinkSet
    from tests.apps.demand.test_strategy import _args

    owner, repo = work
    issue = row("open", 60)
    apply(work, [issue])
    root = strategy.revise(**_args(owner, "refresh-initiative", "initiative"))
    investment = strategy.revise(**_args(owner, "refresh-investment", "investment", root["item_id"]))
    strategy.revise(**_args(owner, "refresh-feature", "feature", investment["item_id"]))
    args = {"key": "refresh-feature", "revision": 1, "expected_link_revision": 0,
            "links": [{"kind": "issue", "target_id": Issue.objects.get(repository=repo).pk}],
            "reason": "Review current GitHub work", "command_id": str(uuid4())}
    operation = "arthexis_strategy_links_replace"

    def fulfill(rows):
        document = snapshot(repo, rows)
        document["refresh_id"] = github_work.scope(actor=owner, repository_id=101)["refresh_id"]
        github_work.reconcile(actor=owner, repository_id=101, document=document)

    with pytest.raises(github_work.WorkRefreshPending):
        product_approval.preview(actor=owner, operation=operation, arguments=args)
    fulfill([issue])
    preview = product_approval.preview(actor=owner, operation=operation, arguments=args)
    approved = product_approval.approve(actor=owner, operation=operation, arguments=args,
                                       expected_digest=preview["approval_digest"])
    with pytest.raises(github_work.WorkRefreshPending):
        product_approval.execute(actor=owner, operation=operation, arguments=args, approval_id=approved)
    assert not StrategicLinkSet.objects.exists()
    fulfill([issue])
    result = product_approval.execute(actor=owner, operation=operation, arguments=args, approval_id=approved)
    assert result["links"] == args["links"]


def test_selected_closed_issue_is_refreshed_but_other_history_is_not(work):
    owner, repo = work
    closed = row("closed", 60)
    apply(work, [closed])
    assert github_work.scope(actor=owner, repository_id=101)["tracked"] == []
    ticket = github_work.request_refresh(actor=owner, repository_id=repo.pk, key="review", issues=[501])
    assert github_work.scope(actor=owner, repository_id=101)["tracked"] == [{"id": 501, "number": 1}]
    document = snapshot(repo, [closed])
    document["refresh_id"] = ticket
    github_work.reconcile(actor=owner, repository_id=101, document=document)
    assert github_work.evidence({repo.pk: {"issues": [501], "pulls": []}}, key="review")
    assert Observation.objects.count() == 1


def test_changed_work_invalidates_review_digest(work):
    from uuid import uuid4

    from django.core.exceptions import PermissionDenied

    from apps.demand import product_approval, strategy
    from apps.demand.models import Issue, StrategicLinkSet
    from tests.apps.demand.test_strategy import _args

    owner, repo = work
    item = row("open", 60)
    apply(work, [item])
    root = strategy.revise(**_args(owner, "changed-initiative", "initiative"))
    args = {"key": "changed-initiative", "revision": root["revision"], "expected_link_revision": 0,
            "links": [{"kind": "issue", "target_id": Issue.objects.get(repository=repo).pk}],
            "reason": "Review current work", "command_id": str(uuid4())}
    operation = "arthexis_strategy_links_replace"

    def fulfill(rows):
        document = snapshot(repo, rows)
        document["refresh_id"] = github_work.scope(actor=owner, repository_id=101)["refresh_id"]
        github_work.reconcile(actor=owner, repository_id=101, document=document)

    with pytest.raises(github_work.WorkRefreshPending):
        product_approval.preview(actor=owner, operation=operation, arguments=args)
    fulfill([item])
    preview = product_approval.preview(actor=owner, operation=operation, arguments=args)
    approval = product_approval.approve(actor=owner, operation=operation, arguments=args,
                                       expected_digest=preview["approval_digest"])
    with pytest.raises(github_work.WorkRefreshPending):
        product_approval.execute(actor=owner, operation=operation, arguments=args, approval_id=approval)
    fulfill([row("closed", 10)])
    with pytest.raises(PermissionDenied):
        product_approval.execute(actor=owner, operation=operation, arguments=args, approval_id=approval)
    assert not StrategicLinkSet.objects.exists()


@pytest.mark.parametrize("changed", ["issue_reopened", "pull_head_moved", "unchanged"])
def test_strategic_acceptance_preview_refreshes_and_binds_live_work(work, monkeypatch, changed):
    from uuid import uuid4

    from apps.demand import product_approval, product_operations, strategic_links, strategy
    from apps.demand.models import Issue, PullRequest, StrategicAcceptance
    from apps.governance.services import GovernanceConflict
    from tests.apps.demand.test_strategy import _args

    owner, repo = work
    opened = row("open", 60)
    closed = row("closed", 30)
    original_pull = pull()
    PullRequest.objects.create(repository=repo, external_id=original_pull["id"], number=original_pull["number"])
    apply(work, [opened], [original_pull])
    apply(work, [closed], [original_pull])
    root = strategy.revise(**_args(owner, "accept-initiative", "initiative"))
    investment = strategy.revise(**_args(owner, "accept-investment", "investment", root["item_id"]))
    strategy.revise(**_args(owner, "accept-feature", "feature", investment["item_id"]))
    base = {"key": "accept-feature", "revision": 1}
    link_args = {**base, "expected_link_revision": 0, "reason": "Review linked work",
                 "command_id": str(uuid4()), "links": [
                     {"kind": "issue", "target_id": Issue.objects.get(repository=repo).pk},
                     {"kind": "pull", "target_id": PullRequest.objects.get(repository=repo).pk},
                 ]}
    link_operation = "arthexis_strategy_links_replace"

    def fulfill(issue=closed, pr=original_pull):
        doc = snapshot(repo, [issue], [pr])
        doc["refresh_id"] = github_work.scope(actor=owner, repository_id=101)["refresh_id"]
        github_work.reconcile(actor=owner, repository_id=101, document=doc)

    with pytest.raises(github_work.WorkRefreshPending):
        product_approval.preview(actor=owner, operation=link_operation, arguments=link_args)
    fulfill()
    proposal = product_approval.preview(actor=owner, operation=link_operation, arguments=link_args)
    approved = product_approval.approve(actor=owner, operation=link_operation, arguments=link_args,
                                       expected_digest=proposal["approval_digest"])
    with pytest.raises(github_work.WorkRefreshPending):
        product_approval.execute(actor=owner, operation=link_operation, arguments=link_args, approval_id=approved)
    fulfill()
    product_approval.execute(actor=owner, operation=link_operation, arguments=link_args, approval_id=approved)

    # Criterion evidence is independent: only the GitHub work digest can invalidate this preview.
    monkeypatch.setattr(strategic_links, "_verification", lambda *_: ("a"*64, "simulation_only"))
    args = {**base, "link_revision": 1, "command_id": str(uuid4()), "verifications": [
        {"criterion": 0, "kind": "simulation", "evidence_id": 1,
         "check": "simulation_success", "reason": "Isolate work freshness from criterion verification"},
    ]}
    preview_operation = "arthexis_strategy_acceptance_preview"
    with pytest.raises(github_work.WorkRefreshPending):
        product_operations.call(actor=owner, operation=preview_operation, arguments=args)
    assert github_work.pending_refresh(actor=owner) == [101]
    fulfill()
    preview = product_operations.call(actor=owner, operation=preview_operation, arguments=args)

    dispatch = {**args, "command_id": str(uuid4()), "expected_digest": preview["evidence_digest"]}
    accept_operation = "arthexis_strategy_accept"
    with pytest.raises(github_work.WorkRefreshPending):
        product_approval.preview(actor=owner, operation=accept_operation, arguments=dispatch)
    issue = row("open", 10) if changed == "issue_reopened" else closed
    pr = pull(head="c"*40) if changed == "pull_head_moved" else original_pull
    fulfill(issue, pr)
    proposal = product_approval.preview(actor=owner, operation=accept_operation, arguments=dispatch)
    approved = product_approval.approve(actor=owner, operation=accept_operation, arguments=dispatch,
                                       expected_digest=proposal["approval_digest"])
    with pytest.raises(github_work.WorkRefreshPending):
        product_approval.execute(actor=owner, operation=accept_operation, arguments=dispatch, approval_id=approved)
    fulfill(issue, pr)
    if changed == "unchanged":
        accepted = product_approval.execute(actor=owner, operation=accept_operation, arguments=dispatch, approval_id=approved)
        assert accepted["evidence"]["github_work"]
        assert strategic_links.delivery(actor=owner, **base)["acceptance_current"]
        # The immutable acceptance is no longer current when linked work reopens.
        ticket = github_work.request_refresh(actor=owner, repository_id=repo.pk, key="new-review",
                                             issues=[501], pulls=[original_pull["id"]])
        fulfill(row("open", 10), original_pull)
        assert ticket == github_work.scope(actor=owner, repository_id=101)["refresh_id"]
        result = strategic_links.delivery(actor=owner, **base)
        assert result["acceptance"] == accepted
        assert not result["acceptance_current"]
        return
    with pytest.raises(GovernanceConflict, match="Acceptance evidence changed"):
        product_approval.execute(actor=owner, operation=accept_operation, arguments=dispatch, approval_id=approved)
    assert not StrategicAcceptance.objects.exists()

    args["command_id"] = str(uuid4())
    with pytest.raises(github_work.WorkRefreshPending):
        product_operations.call(actor=owner, operation=preview_operation, arguments=args)
    fulfill(issue, pr)
    refreshed = product_operations.call(actor=owner, operation=preview_operation, arguments=args)
    assert refreshed["evidence"] == preview["evidence"]
    assert refreshed["evidence_digest"] != preview["evidence_digest"]



def test_live_pull_identity_retained_without_check_observation(work):
    from apps.demand.models import PullRequest, PullObservation

    owner, repo = work
    item = pull()
    apply(work, [], [item])
    identity = PullRequest.objects.get(repository=repo, external_id=item["id"])
    assert identity.latest_id is None
    assert identity.live_projection == item
    with pytest.raises(ConfigurationError, match="Missing explicit observation of tracked pull"):
        apply(work, [], [])
    closed = {**item, "state": "closed", "updated_at": row("closed", 1)["updated_at"]}
    apply(work, [], [closed])
    identity.refresh_from_db()
    assert identity.live_projection == closed
    assert identity.live_observed_at is not None
    apply(work, [], [])
    identity.refresh_from_db()
    assert identity.live_projection == closed
    assert identity.number == item["number"]
    assert PullObservation.objects.count() == 0
    with pytest.raises(ConfigurationError, match="Pull identity or number conflict"):
        apply(work, [], [{**item, "id": 1000}])
    assert PullRequest.objects.count() == 1


def test_every_product_write_has_explicit_work_admission_classification():
    from apps.demand import product_operations, work_admission

    live = work_admission.LIVE_WORK_WRITES
    local = work_admission.LOCAL_OR_HISTORICAL_WRITES
    assert not live & local
    assert live | local == {op.name for op in product_operations.ALL_OPERATIONS if op.write}
    for operation in local:
        assert work_admission.operation_scope(operation, {}) == {}
    with pytest.raises(ConfigurationError, match="Unclassified"):
        work_admission.operation_scope("new_write", {})
