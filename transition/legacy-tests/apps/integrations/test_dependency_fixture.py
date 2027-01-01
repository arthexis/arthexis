import json
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse

from apps.demand import products
from apps.demand.models import DependencySnapshot, Repository
from tests.apps.demand.test_dependency_graph import cover, edge, stamp
from apps.governance.models import OwnerState
from apps.governance.services import bootstrap_owner
from apps.integrations.product_fixture import DependencyFixtureProvider, StrategicFixtureProvider
from apps.integrations.provider import FixturePrincipal
from tests.apps.integrations.test_context import _initialize, _rpc

pytestmark = pytest.mark.django_db


def test_exact_owner_approval_and_capability_isolation(django_user_model):
    owner = django_user_model.objects.create_superuser(username="graph-owner")
    bootstrap_owner(actor=owner)
    a = Repository.objects.create(external_id=1, name="fixture/a")
    b = Repository.objects.create(external_id=2, name="fixture/b")
    products.revise(actor=owner, key="service", expected_revision=0, name="Service", lifecycle="active",
                    components=[{"key": "core", "repository_id": a.pk}], metadata={}, command_id=uuid4())
    time = stamp()
    state = OwnerState.objects.get(pk=1)
    principal = FixturePrincipal(owner.pk, state.epoch, state.context_namespace)
    fixture = DependencyFixtureProvider(principal)
    _initialize(fixture)
    other = StrategicFixtureProvider(principal)
    _initialize(other)
    tools = _rpc(fixture, "tools/list")["result"]["tools"]
    manifest = _rpc(fixture, "tools/call", {"name": "arthexis_operation_catalog", "arguments": {}})["result"]["structuredContent"]
    assert {op["id"]: op["input_schema"] for op in manifest["operations"]} == {tool["name"]: tool["inputSchema"] for tool in tools}
    name = "arthexis_dependency_capture"
    args = {"expected_number": 0, "command_id": str(uuid4()), "coverage": [cover(a, time), cover(b, time)], "edges": [edge(a, b, time)], "freshness_days": 7}

    def rpc(provider, operation, arguments):
        return _rpc(provider, "tools/call", {"name": operation, "arguments": arguments})

    assert rpc(fixture, name, args)["error"]["code"] == -32001
    assert rpc(other, name, args)["error"]["code"] == -32602
    client = Client()
    client.force_login(owner)
    url = reverse("admin:demand_dependencysnapshot_operations")
    data = {"operation": name, "arguments": json.dumps(args)}
    preview = client.post(url, data)
    assert preview.status_code == 200
    assert DependencySnapshot.objects.count() == 0
    approved = client.post(url, {**data, "confirm": "on", "approve_only": "on",
                                 "approval_digest": preview.context["form"].initial["approval_digest"]})
    assert approved.status_code == 200
    approval_id = json.loads(approved.context["result"])["approval_id"]
    assert rpc(fixture, name, {**args, "expected_number": 1, "approval_id": approval_id})["error"]["code"] == -32001
    result = rpc(fixture, name, {**args, "approval_id": approval_id})["result"]["structuredContent"]
    assert rpc(fixture, name, {**args, "approval_id": approval_id})["result"]["structuredContent"] == result
    assert DependencySnapshot.objects.count() == 1
    query = {"snapshot_id": result["snapshot_id"], "section": "coverage", "offset": 0, "limit": 30}
    manual = client.post(url, {"operation": "arthexis_dependency_inspect", "arguments": json.dumps(query)})
    assert json.loads(manual.context["result"]) == rpc(fixture, "arthexis_dependency_inspect", query)["result"]["structuredContent"]
    assert client.post(reverse("admin:demand_dependencysnapshot_add"), {"number": 2}).status_code == 403
    explore = reverse("admin:demand_dependencysnapshot_explore")
    response = client.get(explore, {"snapshot_id": result["snapshot_id"], "direction": "downstream"})
    assert response.status_code == 200 and b"repository:" in response.content
    root = f"repository:{b.pk}"
    drill = client.get(explore, {"snapshot_id": result["snapshot_id"], "direction": "downstream", "root": root})
    assert drill.status_code == 200 and b"component:" in drill.content
    assert drill.context["result"]["total"] == 2
    assert client.post(explore, {}).status_code == 405


def test_complete_mcp_census_pages(django_user_model):
    owner = django_user_model.objects.create_superuser(username="graph-census-owner")
    bootstrap_owner(actor=owner)
    Repository.objects.bulk_create([Repository(external_id=i+1, name=f"fixture/{i}", enabled=i != 5)
                                    for i in range(350)])
    state = OwnerState.objects.get(pk=1)
    fixture = DependencyFixtureProvider(FixturePrincipal(owner.pk, state.epoch, state.context_namespace))
    _initialize(fixture)
    client = Client()
    client.force_login(owner)
    url = reverse("admin:demand_dependencysnapshot_operations")
    a, b, c, missing = list(Repository.objects.order_by("pk")[:4])
    time = stamp()
    args = {"expected_number": 0, "command_id": str(uuid4()), "coverage": [cover(a, time), cover(b, time),
            cover(c, time), cover(missing, time, "inaccessible")],
            "edges": [edge(a, b, time), edge(b, c, time), edge(c, a, time)], "freshness_days": 14}
    name = "arthexis_dependency_capture"
    data = {"operation": name, "arguments": json.dumps(args)}
    preview = client.post(url, data)
    approved = client.post(url, {**data, "confirm": "on", "approve_only": "on",
                                 "approval_digest": preview.context["form"].initial["approval_digest"]})
    approval = json.loads(approved.context["result"])["approval_id"]
    result = _rpc(fixture, "tools/call", {"name": name, "arguments": {**args, "approval_id": approval}})["result"]["structuredContent"]
    offset, seen, statuses = 0, set(), set()
    while offset is not None:
        page = _rpc(fixture, "tools/call", {"name": "arthexis_dependency_inspect", "arguments": {
            "snapshot_id": result["snapshot_id"], "section": "coverage", "offset": offset, "limit": 30,
        }})["result"]["structuredContent"]
        keys = {node["key"] for node in page["items"]}
        assert not seen.intersection(keys) and page["total"] == 350
        seen.update(keys)
        statuses.update(node["observation"]["coverage"] for node in page["items"])
        offset = page["next_cursor"]
    assert len(seen) == 350 and result["freshness_days"] == 14
    assert {"unknown", "observed", "inaccessible", "disabled"} <= statuses
    cycle = _rpc(fixture, "tools/call", {"name": "arthexis_dependency_cycles", "arguments": {
        "snapshot_id": result["snapshot_id"], "offset": 0, "limit": 100,
    }})["result"]["structuredContent"]
    assert cycle["cyclic_component_count"] == 1 and cycle["total"] == 3
    impact = _rpc(fixture, "tools/call", {"name": "arthexis_dependency_impact", "arguments": {
        "snapshot_id": result["snapshot_id"], "root": f"repository:{a.pk}", "direction": "upstream", "offset": 0, "limit": 100,
    }})["result"]["structuredContent"]
    assert impact["total"] == 2 and impact["coverage_gaps"] == 347
