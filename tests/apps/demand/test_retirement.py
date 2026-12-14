from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.demand import products, retirement
from apps.demand.models import Repository, RepositoryDeployment
from apps.governance.services import bootstrap_owner
from apps.nodes.models import Node

pytestmark = pytest.mark.django_db


@pytest.fixture
def catalog(django_user_model):
    owner = django_user_model.objects.create_superuser(username="retirement-owner")
    bootstrap_owner(actor=owner)
    repo = Repository.objects.create(provider="github-inventory-v1", external_id=101,
        name="owner/archive", enabled=False, status="inventory-only")
    Node.objects.create(identifier="first", display_name="First", role="control")
    Node.objects.create(identifier="offline", display_name="Offline", role="satellite", active=False)
    products.revise(actor=owner, key="application", expected_revision=0, command_id=uuid4(),
        name="Application", lifecycle="active", metadata={},
        components=[{"key":"archive", "repository_id":repo.pk}])
    return owner, repo


def inventory(*rows):
    return {"captured_at": timezone.now().isoformat(), "nodes":[
        {"node":node, "complete":complete, "repository_ids":ids}
        for node,complete,ids in rows]}


def test_complete_preview_preserves_history(catalog):
    owner, repo = catalog
    result = retirement.preview(actor=owner, repository_id=repo.pk,
        inventory=inventory(("first",True,[]),("offline",True,[])))
    assert result["eligible"] and not result["provider_authority"]
    assert len(result["products"]) == 1
    assert products.describe(actor=owner,key="application")["components"]
    repo.refresh_from_db()
    assert repo.status == "inventory-only"


@pytest.mark.parametrize("rows, blocker", [
    ([("first",True,[])], "missing tracked system: offline"),
    ([("first",True,[]),("offline",False,[])], "unknown deployment inventory: offline"),
    ([("first",True,[101]),("offline",True,[])], "deployed: first"),
])
def test_blocked(catalog, rows, blocker):
    owner, repo = catalog
    RepositoryDeployment.objects.create(repository=repo,target="offline",request_id="a"*32,
        finished_at=timezone.now(),succeeded=True,document={},digest="b"*64,actor=owner,owner_epoch=1)
    result = retirement.preview(actor=owner, repository_id=repo.pk, inventory=inventory(*rows))
    assert not result["eligible"] and blocker in result["blockers"]


def test_stale_duplicate_and_unauthorized(catalog,django_user_model):
    owner, repo = catalog
    rows = inventory(("first",True,[]),("offline",True,[]))
    rows["captured_at"] = (timezone.now()-timedelta(minutes=6)).isoformat()
    with pytest.raises(ConfigurationError):
        retirement.preview(actor=owner,repository_id=repo.pk,inventory=rows)
    with pytest.raises(ConfigurationError):
        retirement.preview(actor=owner,repository_id=repo.pk,
            inventory=inventory(("first",True,[]),("first",True,[])))
    other = django_user_model.objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        retirement.preview(actor=other,repository_id=repo.pk,inventory=rows)


def test_historical_receipt_requires_assigned_system_verification(catalog):
    owner, repo = catalog
    RepositoryDeployment.objects.create(repository=repo,target="first",request_id="a"*32,
        finished_at=timezone.now(),succeeded=True,document={},digest="b"*64,actor=owner,owner_epoch=1)
    result = retirement.preview(actor=owner,repository_id=repo.pk,
        inventory=inventory(("offline",False,[])))
    assert not result["eligible"] and "missing tracked system: first" in result["blockers"]
    clear = retirement.preview(actor=owner,repository_id=repo.pk,
        inventory=inventory(("first",True,[]),("offline",False,[])))
    assert clear["eligible"] and clear["tracked_nodes"] == ["first"]
    assert RepositoryDeployment.objects.filter(repository=repo).exists()


def test_unassigned_repository_does_not_require_fleet_inventory(catalog):
    owner, repo = catalog
    result = retirement.preview(actor=owner,repository_id=repo.pk,inventory=inventory())
    assert result["eligible"] and result["tracked_nodes"] == []
    result = retirement.preview(actor=owner,repository_id=repo.pk,
        inventory=inventory(("offline",False,[])))
    assert result["eligible"]



def test_gway_report_only_requires_repository_assignments(catalog):
    from apps.demand.retirement_gway import preview_report
    owner, repo = catalog
    report = {"schema": "gway-remote/repository-retirement/v1", "repository": repo.name,
              "repository_id": repo.external_id, "scope": "repository_assigned_systems",
              "identity_verified": True, "deletion_authority": False, "nodes": [],
              "blockers": [], "captured_at": timezone.now().isoformat()}
    result = preview_report(actor=owner, repository=repo, report=report)
    assert result["plan"]["eligible"] and not result["deletion_authority"]
    report["repository_id"] += 1
    with pytest.raises(ConfigurationError):
        preview_report(actor=owner, repository=repo, report=report)
