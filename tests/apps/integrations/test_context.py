"""Portable context, native fixture MCP messages, and manual export."""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils import timezone

from apps.configuration import services as config
from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.demand import services as demand, workspace
from apps.demand.fixture_provider import FixtureSource, Page
from apps.demand.models import Issue, Reservation
from apps.governance.models import OwnerState
from apps.governance.services import bootstrap_owner, recover_owner_locally
from apps.integrations import context, skills
from apps.integrations.provider import FixturePrincipal, FixtureProvider

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup(django_user_model):
    owner = django_user_model.objects.create_superuser(username="context-owner")
    bootstrap_owner(actor=owner)
    document = {"schema_version": 1, "kind": "record",
                "fields": [{"id": "note", "type": "string", "visible": False}]}
    draft = config.create_definition(actor=owner, key="request", document=document)
    draft = config.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    revision = config.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    record = config.create_record(actor=owner, revision_id=revision.pk,
                                  values={"note": "private-value"}, relations={})
    item = demand.create_demand(actor=owner, record_id=record.pk, kind="request")
    repo = demand.register_repository(actor=owner, external_id=51, name="private/repository")
    payload = {"id": 701, "repository_id": 51, "number": 1, "title": "private-title",
               "state": "open", "updated_at": "2026-01-01T00:00:00Z"}
    demand.poll(actor=owner, external_id=51, expected_version=repo.version,
                source=FixtureSource(51, repo.name, (Page((payload,)),)))
    issue = Issue.objects.get(external_id=701)
    demand.link_issue(actor=owner, demand_id=item.pk, issue_id=issue.pk)
    return owner, record, item, repo, issue


def _export(owner, kind, pk):
    return context.export_context(actor=owner, kind=kind, resource_id=pk)


def test_redacted_envelope_and_exact_pin(setup):
    owner, record, item, repo, issue = setup
    for kind, pk in (("workspace", 1), ("demand", item.pk), ("record", record.pk),
                     ("configuration", record.definition_id), ("repository", repo.pk), ("issue", issue.pk)):
        envelope = _export(owner, kind, pk)
        encoded = canonical_json(envelope)
        for secret in ("private-value", "private-title", "private/repository", "approval_digest",
                       "credential_ref", "context-owner"):
            assert secret not in encoded
        assert envelope["locator"] == {"kind": kind, "id": pk}
        assert context.check_context(actor=owner, envelope=envelope)["status"] == "current"
        manifest = skills.get_skill(envelope["skill"]["id"], envelope["skill"]["version"])
        assert manifest["digest"] == envelope["skill"]["digest"]
    assert not Reservation.objects.exists()


def test_context_freshness_tampering_and_foreign_source(setup, monkeypatch):
    owner, record, _, _, _ = setup
    envelope = _export(owner, "record", record.pk)
    config.update_record(actor=owner, record_id=record.pk, expected_version=1,
                         values={"note": "changed"}, relations={})
    assert context.check_context(actor=owner, envelope=envelope)["status"] == "stale"
    tampered = {**envelope, "snapshot": {"version": 2}}
    with pytest.raises(ConfigurationError):
        context.check_context(actor=owner, envelope=tampered)
    foreign = {**envelope, "source": str(uuid4())}
    foreign["digest"] = digest({k: v for k, v in foreign.items() if k != "digest"})
    assert context.check_context(actor=owner, envelope=foreign)["status"] == "foreign"
    now = timezone.now()
    monkeypatch.setattr(timezone, "now", lambda: now + timedelta(minutes=6))
    assert context.check_context(actor=owner, envelope=envelope)["status"] == "expired"


def test_repository_scope_and_conflict_change_context(setup):
    owner, _, item, repo, issue = setup
    original = _export(owner, "demand", item.pk)
    assert original["snapshot"]["issues"]["items"][0]["stale"] is False
    repo.refresh_from_db()
    demand.disable_repository(actor=owner, external_id=51, expected_version=repo.version)
    assert context.check_context(actor=owner, envelope=original)["status"] == "stale"
    current = _export(owner, "issue", issue.pk)
    assert current["snapshot"]["stale"] is True


def _provider(owner):
    state = OwnerState.objects.get(pk=1)
    return FixtureProvider(FixturePrincipal(owner.pk, state.epoch, state.context_namespace))


def _rpc(provider, method, params=None):
    return provider.handle({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})


def _initialize(provider):
    result = _rpc(provider, "initialize", {"protocolVersion": "2025-06-18",
                                          "capabilities": {}, "clientInfo": {"name": "fixture", "version": "1"}})
    if "result" in result:
        assert provider.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    return result


def test_fixture_mcp_typed_read_only_and_identity_injection(setup, django_user_model):
    owner, record, _, _, _ = setup
    provider = _provider(owner)
    assert "error" in _rpc(provider, "tools/list")
    assert _initialize(provider)["result"]["capabilities"] == {"tools": {}}
    tools = _rpc(provider, "tools/list")["result"]["tools"]
    assert {tool["name"] for tool in tools} == {
        "arthexis_context_export", "arthexis_context_check", "arthexis_skill_list",
        "arthexis_skill_get", "arthexis_workflow_describe", "arthexis_workflow_diff",
        "arthexis_operation_catalog", "arthexis_workbench_inbox",
        "arthexis_development_packages", "arthexis_development_package_detail",
        "arthexis_workbench_workflows", "arthexis_workbench_workflow_detail",
        "arthexis_workbench_infrastructure", "arthexis_workbench_deployment_detail",
        "arthexis_workbench_search",
    }
    assert len(tools) == 15
    inbox = _rpc(provider, "tools/call", {
        "name": "arthexis_workbench_inbox", "arguments": {"category": "work", "after_id": 0},
    })["result"]["structuredContent"]
    assert inbox["category"] == "work" and inbox["provider_authority"] is False
    assert "error" in _rpc(provider, "tools/call", {
        "name": "arthexis_workbench_inbox",
        "arguments": {"category": "work", "after_id": 0, "actor_id": owner.pk},
    })
    assert all(tool["annotations"]["readOnlyHint"] for tool in tools)
    result = _rpc(provider, "tools/call", {
        "name": "arthexis_context_export", "arguments": {"kind": "record", "resource_id": record.pk},
    })["result"]
    assert result["structuredContent"]["snapshot"]["version"] == 1
    assert result["content"][0]["text"] == canonical_json(result["structuredContent"])
    for arguments in (
        {"kind": "record", "resource_id": record.pk, "actor_id": owner.pk},
        {"kind": "record", "resource_id": True},
        {"kind": "record", "resource_id": record.pk, "owner_epoch": 1},
    ):
        assert "error" in _rpc(provider, "tools/call", {
            "name": "arthexis_context_export", "arguments": arguments,
        })
    assert "error" in _rpc(provider, "tools/call", {"name": "workspace.reserve", "arguments": {}})
    assert provider.handle({"jsonrpc": "2.0", "method": "tools/call",
                            "params": {"name": "workspace.reserve", "arguments": {}}}) is None
    delegate = django_user_model.objects.create_user(username="delegate")
    assert _initialize(_provider(delegate))["error"]["code"] == -32001
    with pytest.raises(PermissionDenied):
        FixtureProvider({"actor_id": owner.pk})
    assert not Reservation.objects.exists()
    record.refresh_from_db()
    assert record.version == 1


def test_recovery_invalidates_fixture_binding_and_context(setup, django_user_model):
    owner, record, _, _, _ = setup
    provider = _provider(owner)
    _initialize(provider)
    envelope = _export(owner, "record", record.pk)
    second = django_user_model.objects.create_superuser(username="second")
    recover_owner_locally(owner_id=second.pk, expected_epoch=1)
    assert _rpc(provider, "tools/list")["error"]["code"] == -32001
    assert context.check_context(actor=second, envelope=envelope)["status"] == "stale"
    assert _export(second, "record", record.pk)["source"] == envelope["source"]
    assert "result" in _initialize(_provider(second))
    with pytest.raises(PermissionDenied):
        _export(owner, "record", record.pk)


def test_manual_context_matches_service_and_is_not_public(setup, client, django_user_model, monkeypatch):
    owner, record, _, _, _ = setup
    url = reverse("admin:context-export", args=("record", record.pk))
    assert client.get(url).status_code == 403
    delegate = django_user_model.objects.create_user(username="delegate")
    client.force_login(delegate)
    assert client.get(url).status_code == 403
    client.force_login(owner)
    now = timezone.now()
    monkeypatch.setattr(timezone, "now", lambda: now)
    response = client.get(url)
    assert response.status_code == 200
    assert response.json() == _export(owner, "record", record.pk)
    assert "no-store" in response["Cache-Control"]
    assert "attachment" in response["Content-Disposition"]
    assert client.post(url).status_code == 405
    assert b"Share workspace context" in client.get(reverse("admin:demand-workspace")).content
    assert workspace.dashboard(actor=owner)["limit"] == 3


def test_skill_versions_are_pinned_and_results_are_isolated():
    first = skills.get_skill("workspace-context", 1)
    first["guidance"].append("changed")
    assert "changed" not in skills.get_skill("workspace-context", 1)["guidance"]
    for version in (True, 2):
        with pytest.raises(ConfigurationError):
            skills.get_skill("workspace-context", version)


def test_mcp_initialization_order_and_invalid_fixture_binding(setup):
    owner, _, _, _, _ = setup
    provider = _provider(owner)
    assert provider.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert "error" in _rpc(provider, "tools/list")
    params = {"protocolVersion": "2025-06-18", "capabilities": {},
              "clientInfo": {"name": "fixture", "version": "1"}}
    assert "result" in _rpc(provider, "initialize", params)
    assert "error" in _rpc(provider, "tools/list")
    assert provider.handle({"jsonrpc": "2.0", "method": "notifications/initialized",
                            "params": {"actor_id": owner.pk}}) is None
    assert "error" in _rpc(provider, "tools/list")
    assert provider.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert "result" in _rpc(provider, "tools/list")
    assert "error" in _rpc(provider, "initialize", params)
    state = OwnerState.objects.get(pk=1)
    invalid = FixtureProvider(FixturePrincipal(2**100, state.epoch, state.context_namespace))
    assert _rpc(invalid, "initialize", params)["error"]["code"] == -32001
