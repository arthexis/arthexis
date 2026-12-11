"""Catalog/dispatch coverage and manual designer read parity."""

import pytest
from django.urls import reverse

from apps.configuration.codec import digest
from apps.integrations.operations import declarations
from apps.workflows import designer
from apps.workflows.models import ActionIntent, WorkflowInstance
from tests.apps.integrations.test_context import _initialize, _provider, _rpc
from tests.apps.workflows.test_services import setup  # noqa: F401

pytestmark = pytest.mark.django_db


def _call(provider, name, arguments):
    return _rpc(provider, "tools/call", {"name": name, "arguments": arguments})


def test_catalog_matches_discovery_and_is_not_complete(setup):
    owner, _, _ = setup
    provider = _provider(owner)
    _initialize(provider)
    manifest = _call(provider, "arthexis_operation_catalog", {})["result"]["structuredContent"]
    tools = _rpc(provider, "tools/list")["result"]["tools"]
    assert manifest["schema_version"] == 1
    assert manifest["complete"] is False and manifest["live_provider"] is False
    assert manifest["digest"] == digest({k: v for k, v in manifest.items() if k != "digest"})
    assert len({op["id"] for op in manifest["operations"]}) == len(tools)
    assert {op["id"]: op["input_schema"] for op in manifest["operations"]} == {
        tool["name"]: tool["inputSchema"] for tool in tools
    }
    assert all(op["effect"] == "read_with_local_audit" for op in manifest["operations"])
    assert all(op["manual_path"] for op in manifest["operations"])
    assert manifest["complete"] is False
    tools = declarations()
    tools[0]["inputSchema"]["properties"]["kind"]["enum"].append("injected")
    assert "injected" not in declarations()[0]["inputSchema"]["properties"]["kind"]["enum"]


def test_designer_manual_and_mcp_use_same_evidence(setup, client):
    owner, _, revision = setup
    provider = _provider(owner)
    _initialize(provider)
    client.force_login(owner)
    args = {"definition_id": revision.definition_id}
    url = reverse("admin:workflow-designer", args=(revision.definition_id,))
    read = _call(provider, "arthexis_workflow_describe", args)["result"]["structuredContent"]
    assert read == designer.describe(actor=owner, **args)
    response = client.get(url)
    assert response.status_code == 200
    assert response.context["data"] == read
    args["revision_number"] = revision.number
    diff = _call(provider, "arthexis_workflow_diff", args)["result"]["structuredContent"]
    assert diff == designer.semantic_diff(actor=owner, **args)
    response = client.post(url, {"operation": "diff", "revision_number": revision.number})
    assert response.status_code == 200
    assert response.context["result"] == diff
    assert not WorkflowInstance.objects.exists()
    assert not ActionIntent.objects.exists()


def test_catalog_rejects_invalid_arguments_and_unbound_delegate(setup, django_user_model):
    owner, _, revision = setup
    provider = _provider(owner)
    _initialize(provider)
    for args in (
        {"definition_id": True},
        {"definition_id": 0},
        {"definition_id": "1"},
        {"definition_id": 2**53},
        {"definition_id": revision.definition_id, "actor_id": owner.pk},
        {},
    ):
        assert _call(provider, "arthexis_workflow_describe", args)["error"]["code"] == -32602
    for name in ([], {}, "arthexis_workflow_publish", "django.orm"):
        assert _call(provider, name, {})["error"]["code"] == -32602
    assert _call(provider, "arthexis_operation_catalog", {"owner": owner.pk})["error"]["code"] == -32602
    delegate = django_user_model.objects.create_user(username="catalog-delegate")
    assert _initialize(_provider(delegate))["error"]["code"] == -32001
    assert not WorkflowInstance.objects.exists()
    assert not ActionIntent.objects.exists()
