from copy import deepcopy
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.demand import github_work, release_trains
from apps.demand.models import ReleaseTrain, ReleaseTrainInspection, Repository
from apps.governance.services import GovernanceConflict, bootstrap_owner, recover_owner_locally

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup(django_user_model):
    owner = django_user_model.objects.create_superuser(username="train-owner")
    bootstrap_owner(actor=owner)
    rows = []
    for i, key in enumerate(("provider", "client"), 1):
        repo = Repository.objects.create(provider=github_work.PROVIDER, external_id=100+i,
            name="arthexis/"+key, enabled=False, status="inventory-only")
        rows.append({"key": key, "repository": repo.name, "repository_id": repo.external_id,
                     "pull_id": 1000+i, "number": i, "head": "a"*40, "base": "b"*40,
                     "depends_on": [] if i == 1 else [{"key": "provider", "requires": "activation"}]})
    document = {"schema": 1, "key": "coordinated", "issue": {"repository": "arthexis/client", "number": 9},
                "components": rows, "transition": "Activate provider before updating client."}
    return owner, document


def capture(owner, row, head=None):
    stamp = timezone.now().isoformat()
    github_work.reconcile(actor=owner, repository_id=row["repository_id"], document={
        "id": row["repository_id"], "name": row["repository"], "captured_at": stamp,
        "issues": [], "refresh_id": None, "pulls": [{"id": row["pull_id"], "number": row["number"],
        "state": "open", "head": head or row["head"], "base": row["base"], "updated_at": stamp}]})


def checks(document):
    stamp = timezone.now().isoformat().replace("+00:00", "Z")
    return [{"key": row["key"], "head": row["head"], "base": row["base"], "captured_at": stamp,
             "complete": True, "required_checks": ["CI"], "checks": [
                 {"id": row["pull_id"], "name": "CI", "head": row["head"], "conclusion": "success"}]}
            for row in document["components"]]


def test_frozen_dag_and_replay(setup):
    owner, document = setup
    cmd = uuid4()
    train = release_trains.declare(actor=owner, command_id=cmd, document=document)
    reversed_doc = {**document, "components": list(reversed(document["components"]))}
    assert release_trains.declare(actor=owner, command_id=cmd, document=reversed_doc).pk == train.pk
    assert [r["key"] for r in train.manifest["components"]] == ["provider", "client"]
    with pytest.raises(GovernanceConflict):
        release_trains.declare(actor=owner, command_id=cmd, document={**document, "transition": "changed"})
    with pytest.raises(ConfigurationError):
        ReleaseTrain.objects.update(digest="changed")
    cyclic = deepcopy(document)
    cyclic["components"][0]["depends_on"] = [{"key": "client", "requires": "merge"}]
    with pytest.raises(ConfigurationError):
        release_trains.manifest(cyclic)


def test_checks_and_activation_are_separate(setup):
    owner, document = setup
    train = release_trains.declare(actor=owner, command_id=uuid4(), document=document)
    missing = release_trains.inspect(actor=owner, key=train.key)
    assert missing.document["source_checks"] == "unverified"
    for row in document["components"]:
        capture(owner, row)
    ci = checks(document)
    result = release_trains.inspect(actor=owner, key=train.key, checks=ci)
    assert result.document["source_checks"] == "reported_green"
    assert result.document["rollout"] == "unverified"
    assert result.document["execution_authorized"] is False
    assert result.document["components"][1]["blockers"] == ["activation_unverified:provider"]
    assert release_trains.inspect(actor=owner, key=train.key, checks=ci).pk == result.pk
    capture(owner, document["components"][0], head="c"*40)
    moved = release_trains.inspect(actor=owner, key=train.key, checks=ci)
    assert moved.document["source_checks"] == "unverified"
    assert moved.document["components"][0]["source"] == "revision_changed"
    assert ReleaseTrainInspection.objects.count() == 3
    assert release_trains.describe(actor=owner, key=train.key)["inspection_digest"] == moved.digest


def test_checks_require_exact_head_and_freshness(setup):
    from datetime import timedelta
    owner, document = setup
    train = release_trains.declare(actor=owner, command_id=uuid4(), document=document)
    for row in document["components"]:
        capture(owner, row)
    ci = checks(document)
    ci[0]["checks"][0]["head"] = "c"*40
    ci[1]["captured_at"] = (timezone.now()-timedelta(minutes=10)).isoformat().replace("+00:00", "Z")
    result = release_trains.inspect(actor=owner, key=train.key, checks=ci).document
    assert [r["ci"] for r in result["components"]] == ["incomplete_or_not_green", "stale"]
    assert result["source_checks"] == "unverified"


def test_owner_epoch_and_admin(setup, django_user_model, client):
    from django.urls import reverse
    from apps.configuration.codec import canonical_json
    owner, document = setup
    other = django_user_model.objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        release_trains.declare(actor=other, command_id=uuid4(), document=document)
    client.force_login(owner)
    url = reverse("admin:demand_releasetrain_operations")
    assert client.get(url).status_code == 200
    result = client.post(url, {"operation": "declare", "command_id": str(uuid4()), "document": canonical_json(document)})
    assert result.status_code == 200
    assert ReleaseTrain.objects.count() == 1
    result = client.post(url, {"operation": "inspect", "key": document["key"], "document": "[]"})
    assert result.status_code == 200
    assert b"Release trains" in client.get(reverse("admin:index")).content
    assert client.post(url, {"operation": "describe", "key": document["key"]}).status_code == 200
    assert ReleaseTrainInspection.objects.count() == 1
    client.force_login(other)
    assert client.get(url).status_code == 403
    recover_owner_locally(owner_id=other.pk, expected_epoch=1)
    with pytest.raises(GovernanceConflict):
        release_trains.inspect(actor=other, key=document["key"])


def test_native_check_labels_preserve_exact_punctuation(setup):
    owner, document = setup
    train = release_trains.declare(actor=owner, command_id=uuid4(), document=document)
    for row in document["components"]:
        capture(owner, row)
    ci = checks(document)
    labels = ["Tests (Python 3.12)", "NetworkManager uplink / isolated DHCP and routing",
              "SSH config (Debian 12 + 13)"]
    ci[0]["required_checks"] = labels
    ci[0]["checks"] = [
        {"id": 9000 + i, "name": name, "head": ci[0]["head"], "conclusion": "success"}
        for i, name in enumerate(labels)]
    result = release_trains.inspect(actor=owner, key=train.key, checks=ci)
    assert result.document["source_checks"] == "reported_green"
    assert [c["name"] for c in result.document["components"][0]["check_evidence"]["checks"]] == sorted(labels)
    for invalid in ("", "   ", "CI\nInjected", "CI\x00Injected", "x"*201):
        bad = deepcopy(ci)
        bad[0]["checks"][0]["name"] = invalid
        with pytest.raises(ConfigurationError):
            release_trains.inspect(actor=owner, key=train.key, checks=bad)
    bad = deepcopy(ci)
    bad[0]["required_checks"].append(labels[0])
    with pytest.raises(ConfigurationError):
        release_trains.inspect(actor=owner, key=train.key, checks=bad)
    bad = deepcopy(ci)
    bad[0]["required_checks"][0] = labels[0].lower()
    assert release_trains.inspect(actor=owner, key=train.key, checks=bad).document["source_checks"] == "unverified"
