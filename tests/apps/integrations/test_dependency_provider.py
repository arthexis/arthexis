"""Dependency graph operations use the existing authenticated owner relay."""
from uuid import uuid4

import pytest
from django.utils import timezone
from apps.demand import product_operations
from apps.demand.models import DependencySnapshot, Repository
from apps.governance.services import bootstrap_owner, link_account, revoke_account
from apps.integrations.drive_provider import declarations, invoke
from apps.configuration.codec import ConfigurationError
from django.core.exceptions import PermissionDenied

pytestmark = pytest.mark.django_db
SUBJECT = "a" * 24
PREFIX = "arthexis_dependency_"


def test_exact_dependency_catalog_and_owner_scope(django_user_model):
    owner = django_user_model.objects.create_superuser(username="dependency-owner")
    bootstrap_owner(actor=owner)
    repo = Repository.objects.create(provider="github-inventory-v1", external_id=1,
        name="example/consumer", enabled=False, status="inventory-only")
    supplier = Repository.objects.create(provider="github-inventory-v1", external_id=2,
        name="example/supplier", enabled=False, status="inventory-only")
    expected = {op.name:op for op in product_operations.DEPENDENCY_OPERATIONS}
    actual = {t["name"]:t for t in declarations() if t["name"].startswith(PREFIX)}
    assert len(actual)==8 and actual.keys()==expected.keys()
    for name, op in expected.items():
        assert actual[name]["inputSchema"]==op.declaration()["input_schema"]
        assert actual[name]["outputSchema"]==op.declaration()["result_schema"]
        assert actual[name]["annotations"]["readOnlyHint"] is (not op.write)
    def run(name,args,scope="read",subject=SUBJECT):
        return invoke(principal=subject,scope=scope,name=PREFIX+name,arguments=args)
    list_args={"after_id":0,"limit":10}
    with pytest.raises(PermissionDenied):
        run("list",list_args)
    account=link_account(actor=owner,provider="gway-remote",subject=SUBJECT)
    with pytest.raises(PermissionDenied):
        run("list",list_args,subject="b"*24)
    with pytest.raises(ConfigurationError):
        run("list",{**list_args,"actor":owner.pk})
    assert run("list",list_args)["snapshots"]==[]
    stamp=timezone.now().isoformat().replace("+00:00","Z")
    extraction=run("extract",{"repository_id":repo.pk,"source_revision":"a"*40,
        "observed_at":stamp,"module_map":{},"files":[{"path":"requirements.txt",
        "content":"lib @ https://github.com/example/supplier.git@v1"}]})
    assert len(extraction["edges"])==1
    capture={"expected_number":0,"command_id":str(uuid4()),"freshness_days":7,
             "coverage":[extraction["coverage"]],"edges":extraction["edges"]}
    with pytest.raises(PermissionDenied):
        run("capture",capture)
    assert DependencySnapshot.objects.count()==0
    first=run("capture",capture,"execute")
    assert run("capture",capture,"execute")==first
    sid=first["snapshot_id"]
    assert run("inspect",{"snapshot_id":sid,"section":"edges","offset":0,"limit":10})["total"]==1
    root=f"repository:{repo.pk}"
    assert run("impact",{"snapshot_id":sid,"root":root,"direction":"upstream","offset":0,"limit":10})["total"]==1
    assert run("cycles",{"snapshot_id":sid,"offset":0,"limit":10})["total"]==0
    assert run("affected",{"snapshot_id":sid,"root":root,"offset":0,"limit":10})["total"]==0
    incremental={**capture,"base_snapshot_id":sid,"command_id":str(uuid4())}
    del incremental["expected_number"]
    with pytest.raises(PermissionDenied):
        run("incremental",incremental)
    assert run("incremental",incremental,"execute")["number"]==2
    assert not Repository.objects.filter(enabled=True).exists()
    revoke_account(actor=owner,account_id=account.pk,expected_version=1)
    with pytest.raises(PermissionDenied):
        run("list",list_args)
    assert DependencySnapshot.objects.count()==2
