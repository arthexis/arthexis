"""Real inventory metadata is not fixture or provider authority."""
from copy import deepcopy

import pytest
from django.core.exceptions import PermissionDenied
from django.test import Client
from django.urls import reverse

from apps.configuration.codec import ConfigurationError
from apps.demand import inventory
from apps.demand.models import InventoryImport, Issue, Observation, PullRequest, Repository
from apps.governance.services import bootstrap_owner

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    actor = django_user_model.objects.create_superuser(username="inventory-owner")
    bootstrap_owner(actor=actor)
    return actor


@pytest.fixture
def document():
    return {
        "schema_version": 1, "source": "owner-attested-github-inventory",
        "owner": "example", "captured_on": "2026-01-01",
        "repositories": [
            {"id": 11, "name": "example/first", "visibility": "private",
             "archived": False, "default_branch": "main"},
            {"id": 12, "name": "example/history", "visibility": "public",
             "archived": True, "default_branch": "master"},
        ],
        "issues": [{"id": 21, "repository_id": 11, "number": 1, "title": "Review",
                    "state": "open", "updated_at": "2026-01-01T00:00:00Z"}],
        "pull_requests": [{"id": 22, "repository_id": 11, "number": 2, "title": "Change",
                           "state": "open", "updated_at": "2026-01-01T00:00:00Z"}],
    }


def test_preview_commit_replay_and_provider_isolation(owner, document):
    Repository.objects.create(provider="github-fixture-v1", external_id=11, name="fixture/one")
    preview = inventory.preview(actor=owner, document=document)
    assert preview["counts"]["repositories"] == 2
    assert Repository.objects.count() == 1
    assert not Issue.objects.exists() and not InventoryImport.objects.exists()
    result = inventory.commit(actor=owner, document=document, expected_digest=preview["digest"])
    assert not result["provider_authority"] and not result["replayed"]
    assert result["counts"]["pull_references"] == 1
    assert InventoryImport.objects.get().document == document
    assert Issue.objects.get().provider == inventory.PROVIDER
    assert Observation.objects.get().source == "inventory"
    assert not PullRequest.objects.exists()
    assert not Repository.objects.filter(provider=inventory.PROVIDER, enabled=True).exists()
    assert Repository.objects.get(provider=inventory.PROVIDER, external_id=12).status == "archived"
    assert Repository.objects.get(provider="github-fixture-v1", external_id=11).enabled
    again = inventory.commit(actor=owner, document=document, expected_digest=preview["digest"])
    assert again["replayed"] and again["receipt_id"] == result["receipt_id"]
    assert InventoryImport.objects.count() == Observation.objects.count() == 1


def test_invalid_conflict_and_no_partial_import(owner, document):
    invalid = deepcopy(document)
    invalid["repositories"][0]["token"] = "not-allowed"
    with pytest.raises(ConfigurationError):
        inventory.preview(actor=owner, document=invalid)
    invalid = deepcopy(document)
    invalid["pull_requests"][0]["number"] = 1
    with pytest.raises(ConfigurationError):
        inventory.preview(actor=owner, document=invalid)
    with pytest.raises(ConfigurationError):
        inventory.commit(actor=owner, document=document, expected_digest="0"*64)
    Repository.objects.create(provider=inventory.PROVIDER, external_id=12, name="example/conflict",
                              enabled=False, status="archived")
    from apps.configuration.codec import digest
    with pytest.raises(ConfigurationError):
        inventory.commit(actor=owner, document=document, expected_digest=digest(document))
    assert Repository.objects.count() == 1
    assert not InventoryImport.objects.exists() and not Issue.objects.exists()


def test_admin_requires_owner_and_csrf(owner, document, django_user_model):
    from apps.configuration.codec import canonical_json

    c = Client(enforce_csrf_checks=True)
    url = reverse("admin:workbench-inventory")
    assert c.get(url).status_code == 403
    other = django_user_model.objects.create_superuser(username="other-admin")
    c.force_login(other)
    assert c.get(url).status_code == 403
    with pytest.raises(PermissionDenied):
        inventory.preview(actor=other, document=document)
    c.force_login(owner)
    response = c.get(url)
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    payload = {"document": canonical_json(document), "phase": "preview"}
    assert c.post(url, payload).status_code == 403
    payload["csrfmiddlewaretoken"] = c.cookies["csrftoken"].value
    response = c.post(url, payload)
    assert response.status_code == 200
    assert not InventoryImport.objects.exists()
    payload.update(phase="commit", expected_digest=response.context["result"]["digest"])
    assert c.post(url, payload).status_code == 200
    assert InventoryImport.objects.count() == 1
