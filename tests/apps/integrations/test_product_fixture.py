import json
from datetime import timedelta
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.demand.models import Product, ProductOperationApproval, ProductRevision
from apps.governance.models import OwnerState
from apps.governance.services import bootstrap_owner, recover_owner_locally
from apps.integrations.product_fixture import ProductFixtureProvider
from apps.integrations.provider import FixturePrincipal, FixtureProvider
from tests.apps.integrations.test_context import _initialize, _rpc

pytestmark = pytest.mark.django_db


def test_manual_approval_fixture_execution(django_user_model, monkeypatch):
    owner = django_user_model.objects.create_superuser(username="owner")
    bootstrap_owner(actor=owner)
    state = OwnerState.objects.get(pk=1)
    principal = FixturePrincipal(owner.pk, state.epoch, state.context_namespace)
    fixture = ProductFixtureProvider(principal)
    _initialize(fixture)
    tools = _rpc(fixture, "tools/list")["result"]["tools"]
    names = {tool["name"]: tool for tool in tools}
    manifest = _rpc(fixture, "tools/call", {"name": "arthexis_operation_catalog", "arguments": {}})["result"]["structuredContent"]
    assert {op["id"]: op["input_schema"] for op in manifest["operations"]} == {name: tool["inputSchema"] for name, tool in names.items()}
    assert manifest["complete"] is False and manifest["live_provider"] is False
    operation = "arthexis_product_revise"
    assert not names[operation]["annotations"]["readOnlyHint"]
    assert "approval_id" in names[operation]["inputSchema"]["required"]
    assert "outputSchema" in names[operation]
    default = FixtureProvider(principal)
    _initialize(default)
    assert operation not in {tool["name"] for tool in _rpc(default, "tools/list")["result"]["tools"]}
    args = {"key": "catalog", "expected_revision": 0, "command_id": str(uuid4()),
            "name": "Catalog", "lifecycle": "planned", "components": [],
            "metadata": {}, "metadata_schema_id": None}

    def call(values):
        return _rpc(fixture, "tools/call", {"name": operation, "arguments": values})

    assert call(args)["error"]["code"] == -32001
    assert Product.objects.count() == 0
    client = Client()
    client.force_login(owner)
    url = reverse("admin:demand_product_operations")
    data = {"operation": operation, "arguments": json.dumps(args)}
    preview = client.post(url, data)
    fingerprint = preview.context["form"].initial["approval_digest"]
    assert ProductOperationApproval.objects.count() == 0
    tampered = {**args, "name": "Changed"}
    assert client.post(url, {**data, "arguments": json.dumps(tampered), "confirm": "on",
                            "approval_digest": fingerprint}).status_code == 409
    approved = client.post(url, {**data, "confirm": "on", "approval_digest": fingerprint,
                                 "approve_only": "on"})
    assert approved.status_code == 200
    approval_id = json.loads(approved.context["result"])["approval_id"]
    assert Product.objects.count() == 0
    assert call({**tampered, "approval_id": approval_id})["error"]["code"] == -32001
    result = call({**args, "approval_id": approval_id})["result"]["structuredContent"]
    assert call({**args, "approval_id": approval_id})["result"]["structuredContent"] == result
    assert ProductRevision.objects.count() == 1
    read = _rpc(fixture, "tools/call", {"name": "arthexis_product_describe",
                                      "arguments": {"key": "catalog", "revision": None}})
    assert read["result"]["structuredContent"] == result
    now = timezone.now()
    with monkeypatch.context() as patch:
        patch.setattr(timezone, "now", lambda: now + timedelta(minutes=16))
        assert call({**args, "approval_id": approval_id})["error"]["code"] == -32001
    replacement = django_user_model.objects.create_superuser(username="replacement")
    recover_owner_locally(owner_id=replacement.pk, expected_epoch=1)
    assert call({**args, "approval_id": approval_id})["error"]["code"] == -32001
    assert ProductRevision.objects.count() == 1
