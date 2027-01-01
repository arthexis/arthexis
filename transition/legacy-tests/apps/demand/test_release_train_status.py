"""Owner navigation uses immutable evidence without journaling a GET."""
from datetime import timedelta
from uuid import uuid4

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.demand import github_work, release_trains, repository_deployment, repository_runtime
from apps.demand.models import Repository
from tests.apps.demand.test_release_trains import capture, checks, setup  # noqa: F401

pytestmark = pytest.mark.django_db


def test_owner_status_from_list(setup, client, django_user_model, monkeypatch):
    owner, doc = setup
    train = release_trains.declare(actor=owner, document=doc, command_id=uuid4())
    url = reverse("admin:demand_releasetrain_status", args=[train.pk])
    assert client.get(url).status_code == 302
    client.force_login(django_user_model.objects.create_superuser(username="other"))
    assert client.get(url).status_code == 403
    client.force_login(owner)
    page = client.get(reverse("admin:demand_releasetrain_changelist")).content.decode()
    assert f'href="{url}">{train.key}</a>' in page
    assert reverse("admin:workbench-packages") in page
    assert client.post(url).status_code == 405
    assert "No inspection recorded" in client.get(url).content.decode()
    first = release_trains.inspect(actor=owner, key=train.key)
    evidence = checks(doc)
    evidence[0]["captured_at"] = (timezone.now() - timedelta(days=2)).isoformat().replace("+00:00", "Z")
    release_trains.inspect(actor=owner, key=train.key, checks=evidence)
    monkeypatch.setattr(release_trains, "inspect", lambda **kw: pytest.fail("unexpected inspection"))
    with CaptureQueriesContext(connection) as sql:
        response = client.get(url)
    assert not [q for q in sql if q["sql"].split()[0] in {"INSERT", "UPDATE", "DELETE", "REPLACE"}]
    html = response.content.decode()
    assert "no-store" in response["Cache-Control"]
    assert train.digest in html and "stale" in html and "Freeze manifest" not in html
    assert "https://github.com/arthexis/provider/pull/1" in html
    assert f"?inspection={first.pk}" in html
    assert "Latest inspection" in client.get(url, {"inspection": first.pk}).content.decode()
    assert client.get(url, {"inspection": 999999}).status_code == 404


def test_activation_keeps_exact_failed_receipt(setup, client):
    owner, doc = setup
    row = doc["components"][0]
    repo = Repository.objects.get(external_id=row["repository_id"])
    repo.name = "arthexis/arthexis"
    repo.save(update_fields=["name"])
    target = "ocpp-abb-1"
    row.update(repository=repo.name, activation_targets=[target])
    doc.update(schema=2, components=[row])
    train = release_trains.declare(actor=owner, document=doc, command_id=uuid4())
    capture(owner, row)
    refresh = github_work.request_refresh(actor=owner, repository_id=repo.pk, key="status", pulls=[row["pull_id"]])
    stamp = timezone.now().isoformat()
    revision = "d"*40
    github_work.reconcile(actor=owner, repository_id=repo.external_id, document={
        "id": repo.external_id, "name": repo.name, "captured_at": stamp, "issues": [], "refresh_id": refresh,
        "pulls": [{"id": row["pull_id"], "number": row["number"], "state": "merged", "head": row["head"],
                   "base": row["base"], "updated_at": stamp, "merge_commit": revision}]})
    receipt = {"application": "arthexis", "external_id": repo.external_id, "target": target,
               "revision": revision, "request_id": uuid4().hex, "finished_at": stamp,
               "state": "failed", "exit_code": 1, "declaration_sha256": "a"*64}
    repository_deployment.ingest(actor=owner, rows=[receipt, {**receipt, "revision": "e"*40, "request_id": uuid4().hex}])
    proof = {"repository": repo.name, "target": target, "revision": revision,
             "probe": "arthexis_pinned_process", "runtime_state": "healthy", "observed_at": timezone.now().isoformat()}
    repository_runtime.ingest(actor=owner, rows=[proof])
    release_trains.inspect(actor=owner, key=train.key, checks=checks(doc))
    client.force_login(owner)
    url = reverse("admin:demand_releasetrain_status", args=[train.pk])
    html = client.get(url).content.decode()
    assert "Verified now" in html and html.count("Past deployment failure") == 1
    repository_runtime.ingest(actor=owner, rows=[{**proof, "revision": "c"*40, "observed_at": timezone.now().isoformat()}])
    html = client.get(url).content.decode()
    assert "Unverified now" in html and "Verified at inspection" in html
