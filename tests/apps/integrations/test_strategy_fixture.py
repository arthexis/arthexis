import json
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse

from apps.demand.models import StrategicItem, StrategicRevision
from apps.governance.models import OwnerState
from apps.governance.services import bootstrap_owner
from apps.integrations.product_fixture import ProductFixtureProvider, StrategicFixtureProvider
from apps.integrations.provider import FixturePrincipal, FixtureProvider
from tests.apps.integrations.test_context import _initialize, _rpc

pytestmark = pytest.mark.django_db


def test_strategic_manual_confirmation_and_fixture_parity(django_user_model):
    owner = django_user_model.objects.create_superuser(username="strategic-owner")
    bootstrap_owner(actor=owner)
    state = OwnerState.objects.get(pk=1)
    principal = FixturePrincipal(owner.pk, state.epoch, state.context_namespace)
    fixture = StrategicFixtureProvider(principal)
    product = ProductFixtureProvider(principal)
    _initialize(product)
    _initialize(fixture)
    default = FixtureProvider(principal)
    _initialize(default)
    name = "arthexis_strategy_revise"
    tools = _rpc(fixture, "tools/list")["result"]["tools"]
    manifest = _rpc(fixture, "tools/call", {"name": "arthexis_operation_catalog", "arguments": {}})["result"]["structuredContent"]
    assert {op["id"]: op["input_schema"] for op in manifest["operations"]} == {tool["name"]: tool["inputSchema"] for tool in tools}
    assert name not in {tool["name"] for tool in _rpc(default, "tools/list")["result"]["tools"]}
    assert name not in {tool["name"] for tool in _rpc(product, "tools/list")["result"]["tools"]}
    assert "arthexis_product_revise" not in {tool["name"] for tool in tools}
    args = {"key": "strategic-root", "kind": "initiative", "parent_id": None, "expected_revision": 0,
            "title": "Initiative", "outcome": "Measurable outcome", "criteria": ["Review outcome"],
            "constraints": [], "lifecycle": "planned", "product_revision_ids": [], "command_id": str(uuid4())}

    def call(values):
        return _rpc(fixture, "tools/call", {"name": name, "arguments": values})

    assert call(args)["error"]["code"] == -32001
    assert _rpc(product, "tools/call", {"name": name, "arguments": args})["error"]["code"] == -32602
    assert StrategicItem.objects.count() == 0
    client = Client()
    client.force_login(owner)
    url = reverse("admin:demand_strategicitem_operations")
    data = {"operation": name, "arguments": json.dumps(args)}
    preview = client.post(url, data)
    assert preview.status_code == 200
    assert StrategicItem.objects.count() == 0
    approved = client.post(url, {**data, "confirm": "on", "approve_only": "on",
                                 "approval_digest": preview.context["form"].initial["approval_digest"]})
    assert approved.status_code == 200
    approval_id = json.loads(approved.context["result"])["approval_id"]
    assert call({**args, "title": "Tampered", "approval_id": approval_id})["error"]["code"] == -32001
    result = call({**args, "approval_id": approval_id})["result"]["structuredContent"]
    assert call({**args, "approval_id": approval_id})["result"]["structuredContent"] == result
    assert StrategicRevision.objects.count() == 1
    manual = client.post(url, {"operation": "arthexis_strategy_describe",
                               "arguments": json.dumps({"key": args["key"], "revision": 1})})
    assert json.loads(manual.context["result"]) == result
    assert client.post(reverse("admin:demand_strategicitem_add"), {"key": "bypass"}).status_code == 403
    assert client.post(reverse("admin:demand_product_operations"), data).status_code == 400
