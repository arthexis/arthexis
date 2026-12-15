import hashlib
import hmac
import json
from datetime import timedelta
from uuid import uuid4

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.demand import github_hint_queue as queue, github_work
from apps.demand.models import GitHubRefreshHint, GitHubWebhookEnrollment, Issue, Repository, RepositoryWorkCache
from apps.governance.models import OwnerState
from apps.governance.services import bootstrap_owner, local_operation

pytestmark = pytest.mark.django_db
SECRET = "disposable-fixture-key-" + "x" * 32


@pytest.fixture
def enrolled(settings, django_user_model):
    settings.GITHUB_WEBHOOK_SECRET = SECRET
    owner = django_user_model.objects.create_superuser(username="webhook-owner")
    bootstrap_owner(actor=owner)
    epoch = OwnerState.objects.get(pk=1).epoch
    repo = Repository.objects.create(provider=github_work.PROVIDER, external_id=101,
                                     name="arthexis/disposable", enabled=False, status="inventory-only")
    queue.configure(owner, epoch, 101, True)
    return owner, epoch, repo


def send(client, *, delivery=None, bad=False, repo_id=101, event="issues", state="closed"):
    repository = {"id": repo_id, "full_name": "arthexis/disposable"}
    payload = {"repository": repository, "issue": {"id": 501, "number": 1, "state": state,
                                                    "body": "not retained"}}
    if event == "pull_request":
        payload = {"repository": repository, "number": 2, "pull_request": {
            "id": 999, "number": 2, "base": {"repo": repository}}}
    body = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    return client.post(reverse("github-work-webhook"), body, content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256="sha256="+"0"*64 if bad else signature,
        HTTP_X_GITHUB_EVENT=event, HTTP_X_GITHUB_DELIVERY=str(delivery or uuid4()))


def source_row(state, age=10):
    return {"id": 501, "repository_id": 101, "number": 1, "title": "Current",
            "state": state, "updated_at": (timezone.now()-timedelta(seconds=age)).replace(
                microsecond=0).isoformat().replace("+00:00", "Z")}


def finish(enrolled, batch, doc):
    owner, epoch, _ = enrolled
    with local_operation(actor=owner, operation="github.work.collect", resource="catalog"):
        return queue.finish(owner, epoch, 101, {"hint_ids": batch["hint_ids"],
                     "full": batch["full"], "document": doc})


def test_signed_only_dedup_and_no_payload_state(client, enrolled, settings):
    delivery = uuid4()
    assert send(client, bad=True).status_code == 400
    assert send(client, repo_id=102).status_code == 404
    assert send(client, event="push").status_code == 400
    assert send(client, delivery=delivery).status_code == 202
    assert send(client, delivery=delivery, state="open").status_code == 202
    assert GitHubRefreshHint.objects.count() == 1
    assert Issue.objects.count() == 0
    settings.GITHUB_WEBHOOK_SECRET = ""
    assert send(client).status_code == 404



def test_exact_coalesces_retries_and_ignores_old_delivery(client, enrolled):
    owner, epoch, repo = enrolled
    GitHubWebhookEnrollment.objects.update(repaired_at=timezone.now())
    assert send(client).status_code == 202
    assert send(client).status_code == 202
    batch = queue.scope(owner, epoch, 101)
    assert not batch["full"]
    assert batch["scope"]["tracked"] == [{"id": 501, "number": 1}]
    assert len(batch["hint_ids"]) == 2
    doc = {"id": 101, "name": repo.name, "captured_at": timezone.now().isoformat(),
           "issues": [source_row("open")]}
    with pytest.raises(ConfigurationError):
        finish(enrolled, batch, {**doc, "issues": []})
    assert GitHubRefreshHint.objects.filter(processed_at__isnull=True).count() == 2
    assert send(client, state="closed").status_code == 202
    finish(enrolled, batch, doc)
    assert Issue.objects.get().state == "open"
    assert GitHubRefreshHint.objects.filter(processed_at__isnull=True).count() == 1
    assert RepositoryWorkCache.objects.count() == 0


def test_background_pr_repair_preserves_or_invalidates_review(client, enrolled):
    owner, epoch, repo = enrolled
    ticket = github_work.request_refresh(actor=owner, repository_id=repo.pk, key="review")
    item = {"id": 999, "number": 2, "state": "open", "head": "a"*40, "base": "b"*40,
            "updated_at": source_row("open")["updated_at"]}
    def document(head):
        return {"id": 101, "name": repo.name, "captured_at": timezone.now().isoformat(),
                "issues": [], "pulls": [{**item, "head": head}], "refresh_id": ticket}
    assert send(client, event="pull_request").status_code == 202
    batch = queue.scope(owner, epoch, 101)
    assert batch["full"]
    with pytest.raises(ConfigurationError, match="Explicit work refresh pending"):
        finish(enrolled, batch, document("a"*40))
    github_work.reconcile(actor=owner, repository_id=101, document=document("a"*40))
    before = RepositoryWorkCache.objects.get()
    finish(enrolled, batch, document("a"*40))
    after = github_work.require_current(repo, key="review")
    assert after.captured_at == before.captured_at
    assert after.membership_digest == before.membership_digest
    assert send(client, event="pull_request").status_code == 202
    finish(enrolled, queue.scope(owner, epoch, 101), document("c"*40))
    assert RepositoryWorkCache.objects.get().pulls[0]["head"] == "c"*40
    with pytest.raises(ConfigurationError):
        github_work.require_current(repo, key="review")


def test_periodic_repair_and_stale_source_cannot_regress(enrolled, client):
    owner, epoch, repo = enrolled
    assert queue.pending(epoch) == [101]
    batch = queue.scope(owner, epoch, 101)
    assert batch["full"] and batch["hint_ids"] == []
    def document(item):
        return {"id": 101, "name": repo.name, "captured_at": timezone.now().isoformat(),
                "issues": [item], "pulls": [], "refresh_id": None}
    finish(enrolled, batch, document(source_row("closed", 30)))
    assert queue.pending(epoch) == []
    assert send(client, state="closed").status_code == 202
    batch = queue.scope(owner, epoch, 101)
    finish(enrolled, batch, {"id": 101, "name": repo.name, "captured_at": timezone.now().isoformat(),
                            "issues": [source_row("open", 10)]})
    assert Issue.objects.get().state == "open"
    assert queue.pending(epoch) == [101]
    assert send(client, state="closed").status_code == 202
    batch = queue.scope(owner, epoch, 101)
    with pytest.raises(ConfigurationError, match="revision conflict"):
        finish(enrolled, batch, document(source_row("closed", 30)))
    assert Issue.objects.get().state == "open"
    assert GitHubRefreshHint.objects.filter(processed_at__isnull=True).count() == 1
    finish(enrolled, batch, document(source_row("open", 5)))
    assert queue.pending(epoch) == []


def test_exact_provider_uses_only_scoped_identity_and_item():
    import runpy
    from pathlib import Path
    provider = runpy.run_path(str(Path(__file__).resolve().parents[3] / "scripts/github-work.py"))
    calls = []
    class Source:
        def call(self, method, path):
            calls.append((method, path))
            if path.endswith("/issues/1"):
                return 200, {**source_row("open"), "repository_url": "https://api.github.com/repos/arthexis/disposable",
                             "body": "not retained"}
            return 200, {"id": 101, "full_name": "arthexis/disposable"}
    result = provider["collect_exact_issues"](Source(), {"id": 101, "name": "arthexis/disposable",
                                                       "tracked": [{"id": 501, "number": 1}]})
    assert len(calls) == 3
    assert calls[-1] == ("GET", "repos/arthexis/disposable/issues/1")
    assert "body" not in result["issues"][0]
