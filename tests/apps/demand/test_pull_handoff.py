"""PR handoff discovery and server-side intent policy."""
from datetime import timedelta
from uuid import uuid4
from urllib.parse import parse_qs, urlsplit

import pytest
from django.core.cache import cache
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.demand import products, workbench_delivery, workbench_queue
from apps.demand.models import DriveAttempt, PullRequest, Repository, RepositoryWorkCache
from tests.apps.demand.test_issue_drives import selected

pytestmark = pytest.mark.django_db


def _product(owner, repo):
    products.revise(actor=owner, key="pr-work", expected_revision=0, command_id=uuid4(),
        name="PR work", lifecycle="active", metadata={},
        components=[{"key": "repo", "repository_id": repo.pk}])


def _pull(repo, number, state="open", *, age=timedelta(0), conflict=False):
    now = timezone.now() - age
    return PullRequest.objects.create(repository=repo, number=number, external_id=1000 + number,
        live_observed_at=now, conflict=conflict,
        live_projection={"id": 1000 + number, "number": number, "state": state,
                         "head": "a"*40, "base": "b"*40, "updated_at": now.isoformat()})


def test_open_pr_handoff_is_read_only_and_closed_prs_disappear(selected, django_user_model):
    owner, repo = selected
    _product(owner, repo)
    row = _pull(repo, 8)
    closed = _pull(repo, 9, "closed")
    merged = _pull(repo, 10, "merged")
    stale = _pull(repo, 11, age=timedelta(days=2))
    conflict = _pull(repo, 12, conflict=True)
    other = Repository.objects.create(provider=repo.provider, external_id=9955,
        name="arthexis/dormant", enabled=False, status="inventory-only")
    out_of_scope = _pull(other, 13)
    client = Client()
    client.force_login(owner)
    url = reverse("admin:demand-drive-pull", args=[row.pk])
    dashboard = client.get(reverse("admin:demand-workspace")).content.decode()
    assert f'{url}?action=review' in dashboard and f'{url}?action=ci' in dashboard
    assert f'{url}?action=merge' in dashboard
    for excluded in (closed, merged, stale, conflict, out_of_scope):
        hidden_url = reverse("admin:demand-drive-pull", args=[excluded.pk])
        assert hidden_url not in dashboard
        assert client.get(hidden_url).status_code == 404

    cache_count = RepositoryWorkCache.objects.count()
    response = client.get(url, {"action": "merge"})
    assert response.status_code == 200
    assert b'id="drive-copy" disabled' in response.content
    assert b'id="drive-launch" href="https://chatgpt.com/"' in response.content
    assert b'navigator.clipboard.writeText(prompt.value)' in response.content
    assert b'/static/demand/drive.js' not in response.content
    prompt = response.context["prompt"]
    assert "PR #8" in prompt and "a"*40 in prompt and "b"*40 in prompt
    assert "exact current head passes all required CI" in prompt
    assert "ordinary configured deployment" in prompt
    assert "only after acceptance" in prompt
    assert "not a Drive checkpoint" in prompt
    assert "stop and report the change" in prompt
    assert client.post(url, {"action": "merge"}).status_code == 405
    assert not DriveAttempt.objects.exists()
    assert RepositoryWorkCache.objects.count() == cache_count
    assert client.get(url, {"action": "deploy_now"}).status_code == 409
    assert b'id="drive-launch"' not in client.get(url, {"action": "deploy_now"}).content
    row.live_projection = {**row.live_projection, "state": "merged"}
    row.save(update_fields=["live_projection"])
    assert client.get(url).status_code == 404
    assert not workbench_queue.overview(actor=owner)["pulls"]

    unrelated = django_user_model.objects.create_superuser(username="unrelated-pr-owner")
    client.force_login(unrelated)
    assert client.get(url).status_code == 403


def test_ci_actions_match_current_evidence_on_queue_and_direct_page(selected, monkeypatch):
    owner, repo = selected
    _product(owner, repo)
    row = _pull(repo, 8)
    client = Client()
    client.force_login(owner)
    url = reverse("admin:demand-drive-pull", args=[row.pk])
    status = "failed"

    def check(pull, evidence, now):
        return {"ci": status, "check_status": status, "review_action": status,
                "check_observed_at": now}

    monkeypatch.setattr(workbench_delivery, "_check_status", check)
    def actions():
        return [item["key"] for item in workbench_queue.overview(actor=owner)["pulls"][0]["pr_actions"]]
    assert actions() == ["review", "ci"]
    assert client.get(url, {"action": "ci"}).status_code == 200
    assert client.get(url, {"action": "merge"}).status_code == 409
    status = "reported_green"
    assert actions() == ["review", "merge"]
    assert client.get(url, {"action": "ci"}).status_code == 409
    assert client.get(url, {"action": "merge"}).status_code == 200
    row.live_projection = {**row.live_projection, "head": "invalid"}
    row.save(update_fields=["live_projection"])
    assert actions() == []
    assert client.get(url).status_code == 409


def test_public_login_returns_to_exact_pr_handoff(selected, settings):
    settings.PUBLIC_WEB = True
    settings.SESSION_COOKIE_SECURE = True
    settings.CSRF_COOKIE_SECURE = True
    cache.clear()
    owner, repo = selected
    owner.set_password("fixture-owner-password")
    owner.save(update_fields=["password"])
    _product(owner, repo)
    row = _pull(repo, 8)
    target = reverse("admin:demand-drive-pull", args=[row.pk]) + "?action=review&utm_source=chatgpt.com"
    browser = Client(enforce_csrf_checks=True)
    redirected = browser.get(target, secure=True)
    assert redirected.status_code == 302
    assert parse_qs(urlsplit(redirected.url).query) == {"next": [target]}
    login = browser.get(redirected.url, secure=True)
    assert login.status_code == 200
    assert login.context["next"] == target
    assert "no-store" in login["Cache-Control"]
    result = browser.post(redirected.url, {
        "username": owner.username, "password": "fixture-owner-password",
        "next": target, "csrfmiddlewaretoken": login.cookies["csrftoken"].value,
    }, secure=True, HTTP_ORIGIN="https://testserver")
    assert result.status_code == 302
    assert result.url == target
    page = browser.get(result.url, secure=True)
    assert page.status_code == 200
    assert page.context["title"] == "PR in Chat"
    assert "PR #8" in page.context["prompt"]
    assert not DriveAttempt.objects.exists()
    browser.logout()
    assert browser.get(target, secure=True).url == redirected.url
