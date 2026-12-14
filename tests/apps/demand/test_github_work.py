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
    apply(work, [])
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
