import json
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse

from apps.demand import strategic_links
from apps.demand.models import StrategicAcceptance, StrategicItem, StrategicRevision
from apps.governance.models import OwnerState
from apps.governance.services import bootstrap_owner
from apps.integrations.product_fixture import ProductFixtureProvider, StrategicFixtureProvider
from apps.integrations.provider import FixturePrincipal, FixtureProvider
from tests.apps.integrations.test_context import _initialize, _rpc
from tests.apps.demand.test_changes import observe, payload, setup
from tests.apps.demand.test_strategic_links import _hierarchy, _entry, _verify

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
            "constraints": [], "lifecycle": "planned", "product_revision_ids": [], "metadata": {},
            "metadata_schema_id": None, "command_id": str(uuid4())}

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


def test_exact_link_and_acceptance_approval(setup):
    owner, _, _ = setup
    _hierarchy(owner)
    observation = observe(owner, payload())
    state = OwnerState.objects.get(pk=1)
    fixture = StrategicFixtureProvider(FixturePrincipal(owner.pk, state.epoch, state.context_namespace))
    _initialize(fixture)
    client = Client()
    client.force_login(owner)
    url = reverse("admin:demand_strategicitem_operations")

    def rpc(name, args):
        return _rpc(fixture, "tools/call", {"name": name, "arguments": args})

    def approve(name, args):
        data = {"operation": name, "arguments": json.dumps(args)}
        preview = client.post(url, data)
        assert preview.status_code == 200
        result = client.post(url, {**data, "confirm": "on", "approve_only": "on",
                                   "approval_digest": preview.context["form"].initial["approval_digest"]})
        assert result.status_code == 200
        return json.loads(result.context["result"])["approval_id"]

    name = "arthexis_strategy_links_replace"
    args = {"key": "first", "revision": 1, "expected_link_revision": 0,
            "links": [_entry("pull", observation.pull_id), _entry("pull_observation", observation.pk)],
            "reason": "Reviewed links", "command_id": str(uuid4())}
    approval = approve(name, args)
    assert rpc(name, {**args, "reason": "Changed", "approval_id": approval})["error"]["code"] == -32001
    assert strategic_links.inspect(actor=owner, key="first", revision=1)["link_set"] is None
    link_set = rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"]
    assert link_set["number"] == 1
    assert rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"] == link_set
    evidence_args = {"key": "first", "revision": 1, "link_revision": 1, "verifications": _verify(observation)}
    preview = rpc("arthexis_strategy_acceptance_preview", evidence_args)["result"]["structuredContent"]
    name = "arthexis_strategy_accept"
    args = {**evidence_args, "expected_digest": preview["evidence_digest"], "command_id": str(uuid4())}
    assert rpc(name, args)["error"]["code"] == -32001
    approval = approve(name, args)
    assert StrategicAcceptance.objects.count() == 0
    assert rpc(name, {**args, "expected_digest": "0"*64, "approval_id": approval})["error"]["code"] == -32001
    accepted = rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"]
    assert rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"] == accepted
    assert StrategicAcceptance.objects.count() == 1
    result = rpc("arthexis_strategy_delivery", {"key": "first", "revision": 1, "link_revision": None})["result"]["structuredContent"]
    assert result["acceptance_current"] and result["acceptance"] == accepted
