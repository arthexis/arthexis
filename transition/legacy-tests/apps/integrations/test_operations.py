"""Catalog/dispatch coverage and retired fixture rejection."""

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


def test_retired_fixture_tools_do_not_dispatch(setup, client):
    owner, _, revision = setup
    provider = _provider(owner)
    _initialize(provider)
    client.force_login(owner)
    args = {"definition_id": revision.definition_id}
    url = reverse("admin:workflow-designer", args=(revision.definition_id,))
    response = client.get(url)
    assert response.status_code == 200
    assert response.context["data"] == designer.describe(actor=owner, **args)
    retired = {
        "workflow_describe": args,
        "workflow_diff": {**args, "revision_number": revision.number},
        "workbench_workflows": {"scope": "active", "after_id": 0},
        "workbench_workflow_detail": {"instance_id": 1},
        "workbench_infrastructure": {"scope": "nodes", "after_id": 0},
        "workbench_deployment_detail": {"plan_id": 1},
        "workbench_inbox": {"category": "work", "after_id": 0},
        "workbench_search": {"query": "workflow"},
    }
    for suffix, arguments in retired.items():
        assert _call(provider, "arthexis_" + suffix, arguments)["error"]["code"] == -32602
    assert not WorkflowInstance.objects.exists()
    assert not ActionIntent.objects.exists()


def test_catalog_rejects_invalid_arguments_and_unbound_delegate(setup, django_user_model):
    owner, _, revision = setup
    provider = _provider(owner)
    _initialize(provider)
    for args in (
        {"package_id": True},
        {"package_id": 0},
        {"package_id": "1"},
        {"package_id": 2**53},
        {"package_id": revision.definition_id, "actor_id": owner.pk},
        {},
    ):
        assert _call(provider, "arthexis_development_package_detail", args)["error"]["code"] == -32602
    for name in ([], {}, "arthexis_workflow_publish", "django.orm"):
        assert _call(provider, name, {})["error"]["code"] == -32602
    assert _call(provider, "arthexis_operation_catalog", {"owner": owner.pk})["error"]["code"] == -32602
    delegate = django_user_model.objects.create_user(username="catalog-delegate")
    assert _initialize(_provider(delegate))["error"]["code"] == -32001
    assert not WorkflowInstance.objects.exists()
    assert not ActionIntent.objects.exists()
