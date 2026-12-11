import json
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse

from apps.demand.models import DependencySnapshot, Repository
from apps.governance.models import OwnerState
from apps.governance.services import bootstrap_owner
from apps.integrations.product_fixture import DependencyFixtureProvider, StrategicFixtureProvider
from apps.integrations.provider import FixturePrincipal
from tests.apps.integrations.test_context import _initialize, _rpc

pytestmark = pytest.mark.django_db


def test_exact_owner_approval_and_capability_isolation(django_user_model):
    owner = django_user_model.objects.create_superuser(username="graph-owner")
    bootstrap_owner(actor=owner)
    Repository.objects.create(external_id=1, name="fixture/a")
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
    args = {"expected_number": 0, "command_id": str(uuid4()), "coverage": [], "edges": [], "freshness_days": 7}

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
