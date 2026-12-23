"""Terminal receipt import and replay boundaries for the product catalog."""
from uuid import uuid4

import pytest
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.demand.models import Repository, RepositoryDeployment
from apps.demand.repository_deployment import ingest
from apps.governance.services import bootstrap_owner

pytestmark = pytest.mark.django_db


@pytest.fixture
def historical_failure(django_user_model):
    owner = django_user_model.objects.create_superuser(username="catalog-owner")
    bootstrap_owner(actor=owner)
    repo = Repository.objects.create(
        provider="github-inventory-v1", external_id=44, name="arthexis/arthexis",
        enabled=False, status="inventory-only",
    )
    return owner, {
        "application": "arthexis", "external_id": repo.external_id, "target": "test-node",
        "request_id": uuid4().hex, "revision": "b" * 40, "state": "failed",
        "exit_code": None, "finished_at": timezone.now().isoformat(),
        "declaration_sha256": "c" * 64,
    }


def test_unknown_exit_is_immutable_on_replay(historical_failure):
    owner, receipt = historical_failure
    assert ingest(actor=owner, rows=[receipt])["created"] == 1
    assert ingest(actor=owner, rows=[receipt])["created"] == 0
    with pytest.raises(ConfigurationError, match="Conflicting terminal receipt"):
        ingest(actor=owner, rows=[dict(receipt, exit_code=1)])
    saved = RepositoryDeployment.objects.get()
    assert not saved.succeeded
    assert saved.document == receipt
    assert saved.digest == digest(receipt)


@pytest.mark.parametrize("state, code", [
    ("accepted", None), ("running", None), ("running", 1), ("uncertain", None),
    ("succeeded", None), ("failed", 0), ("failed", True), ("failed", 256),
])
def test_invalid_second_receipt_rolls_back_batch(historical_failure, state, code):
    owner, receipt = historical_failure
    invalid = dict(receipt, request_id=uuid4().hex, state=state, exit_code=code)
    with pytest.raises(ConfigurationError):
        ingest(actor=owner, rows=[receipt, invalid])
    assert not RepositoryDeployment.objects.exists()
