import hashlib
import hmac
import json
import time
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
    settings.GITHUB_WEBHOOK_LEGACY_SCOPE = "101:1:arthexis/disposable"
    owner = django_user_model.objects.create_superuser(username="webhook-owner")
    bootstrap_owner(actor=owner)
    epoch = OwnerState.objects.get(pk=1).epoch
    repo = Repository.objects.create(provider=github_work.PROVIDER, external_id=101,
                                     name="arthexis/disposable", enabled=False, status="inventory-only")
    queue.configure(owner, epoch, 101, True)
    return owner, epoch, repo


def send(client, *, delivery=None, bad=False, repo_id=101, event="issues", state="closed", name="arthexis/disposable", key=SECRET):
    repository = {"id": repo_id, "full_name": name}
    payload = {"repository": repository, "issue": {"id": 501, "number": 1, "state": state,
                                                    "body": "not retained"}}
    if event == "pull_request":
        payload = {"repository": repository, "number": 2, "pull_request": {
            "id": 999, "number": 2, "base": {"repo": repository}}}
    body = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(key.encode(), body, hashlib.sha256).hexdigest()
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


def private_record(directory, repo, epoch, key, previous=None, expires=None):
    path = directory / f"{repo.external_id}-{epoch}.json"
    path.write_text(json.dumps({"version": 1, "repository_id": repo.external_id,
        "repository": repo.name, "owner_epoch": epoch, "generation": str(uuid4()), "active": key,
        "previous": previous, "previous_until": expires}))
    path.chmod(0o600)
    return path


def test_scoped_keys_isolate_repositories(client, enrolled, settings, tmp_path):
    from apps.demand import webhook_keys
    owner, epoch, repo = enrolled
    other = Repository.objects.create(provider=github_work.PROVIDER, external_id=102,
        name="arthexis/other", enabled=False, status="inventory-only")
    queue.configure(owner, epoch, 102, True)
    tmp_path.chmod(0o700)
    settings.GITHUB_WEBHOOK_KEY_DIR = str(tmp_path)
    key1, key2 = webhook_keys.generate(), webhook_keys.generate()
    assert len(key1) == len(key2) == 64 and key1 != key2
    path = private_record(tmp_path, repo, epoch, key1)
    private_record(tmp_path, other, epoch, key2)
    assert send(client, key=key1).status_code == 202
    assert send(client, repo_id=102, name=other.name, key=key1).status_code == 400
    assert send(client, repo_id=102, name=other.name, key=key2).status_code == 202
    assert send(client, key=SECRET).status_code == 400
    path.unlink()
    assert send(client, key=SECRET).status_code == 404
    assert GitHubRefreshHint.objects.count() == 2


def test_key_rotation_and_private_store(client, enrolled, settings, tmp_path):
    from apps.demand import webhook_keys
    _, epoch, repo = enrolled
    tmp_path.chmod(0o700)
    settings.GITHUB_WEBHOOK_KEY_DIR = str(tmp_path)
    old, new = webhook_keys.generate(), webhook_keys.generate()
    now = int(time.time())
    path = private_record(tmp_path, repo, epoch, new, old, now+60)
    assert send(client, key=old).status_code == 202
    assert send(client, key=new).status_code == 202
    private_record(tmp_path, repo, epoch, new, old, now-1)
    assert send(client, key=old).status_code == 400
    assert send(client, key=new).status_code == 202
    private_record(tmp_path, repo, epoch, new, old, now+90000)
    assert send(client, key=new).status_code == 404
    private_record(tmp_path, repo, epoch, new)
    path.chmod(0o644)
    assert send(client, key=new).status_code == 404
    path.unlink()
    target = tmp_path / "target"
    target.write_text("not a key record")
    path.symlink_to(target)
    assert send(client, key=new).status_code == 404


def test_legacy_scope_and_epoch_are_exact(client, enrolled, settings):
    from apps.governance.services import recover_owner_locally
    owner, epoch, repo = enrolled
    other = Repository.objects.create(provider=github_work.PROVIDER, external_id=102,
        name="arthexis/other", enabled=False, status="inventory-only")
    queue.configure(owner, epoch, 102, True)
    assert send(client, repo_id=102, name=other.name).status_code == 404
    recover_owner_locally(owner_id=owner.pk, expected_epoch=epoch)
    queue.configure(owner, epoch+1, repo.external_id, True)
    assert send(client).status_code == 404


def test_private_install_idempotence_and_stale_rotation(enrolled, settings, tmp_path, monkeypatch):
    from apps.demand import webhook_keys as keys, webhook_key_install as installer
    _, epoch, repo = enrolled
    tmp_path.chmod(0o700)
    settings.GITHUB_WEBHOOK_KEY_DIR = str(tmp_path)
    args = {"repository_id": repo.external_id, "name": repo.name, "epoch": epoch}
    initial, rotated = str(uuid4()), str(uuid4())
    old, new = keys.generate(), keys.generate()
    first = installer.install(**args, generation=initial, expected_generation=None, material=old)
    assert set(first) == {"repository_id", "owner_epoch", "generation", "previous_until"}
    assert first == installer.install(**args, generation=initial, expected_generation=None, material=old)
    assert keys.candidates(repo.external_id, repo.name, epoch) == (old.encode(),)
    with pytest.raises(keys.KeyUnavailable):
        installer.install(**args, generation=rotated, expected_generation=None, material=new)
    receipt = installer.install(**args, generation=rotated, expected_generation=initial,
                                material=new, overlap_seconds=60)
    assert keys.candidates(repo.external_id, repo.name, epoch) == (new.encode(), old.encode())
    with monkeypatch.context() as patch:
        patch.setattr(installer.time, "time", lambda: receipt["previous_until"] + 1)
        assert receipt == installer.install(**args, generation=rotated, expected_generation=initial,
                                            material=new, overlap_seconds=60)
        assert keys.candidates(repo.external_id, repo.name, epoch) == (new.encode(),)
    with pytest.raises(keys.KeyUnavailable):
        installer.install(**args, generation=rotated, expected_generation=initial, material=old)
    with pytest.raises(keys.KeyUnavailable):
        installer.install(**args, generation=initial, expected_generation=None, material=old)
    assert len(list(tmp_path.iterdir())) == 1


def test_signed_ping_is_readiness_only(client, enrolled, settings, tmp_path):
    from apps.demand import webhook_keys
    _, epoch, repo = enrolled
    tmp_path.chmod(0o700)
    settings.GITHUB_WEBHOOK_KEY_DIR = str(tmp_path)
    material = webhook_keys.generate()
    private_record(tmp_path, repo, epoch, material)
    body = json.dumps({"repository":{"id":repo.external_id,"full_name":repo.name}}).encode()
    signature = "sha256="+hmac.new(material.encode(),body,hashlib.sha256).hexdigest()
    for path in ("/webhooks/github/work", "/webhooks/github/work/"):
        headers = {"HTTP_X_GITHUB_EVENT":"ping","HTTP_X_GITHUB_DELIVERY":str(uuid4()),
                   "HTTP_X_HUB_SIGNATURE_256":signature}
        assert client.post(path,body,content_type="application/json",**headers).status_code==202
        assert client.post(path,body,content_type="application/json",
            **{**headers,"HTTP_X_HUB_SIGNATURE_256":"sha256="+"0"*64}).status_code==400
        assert client.post(path,body,content_type="application/json",
            **{**headers,"HTTP_X_GITHUB_DELIVERY":"invalid"}).status_code==400
    assert not GitHubRefreshHint.objects.exists()
