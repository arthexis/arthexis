import json
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.demand import dependency_graph, portfolio
from apps.demand.models import Issue, PortfolioSnapshot, PortfolioWorkEstimate, Repository
from apps.governance.models import OwnerState
from apps.governance.services import bootstrap_owner
from apps.integrations.product_fixture import PortfolioFixtureProvider, DependencyFixtureProvider
from apps.integrations.provider import FixturePrincipal
from tests.apps.integrations.test_context import _initialize, _rpc

pytestmark = pytest.mark.django_db


def test_portfolio_manual_approval_and_fixture_parity(django_user_model):
    owner = django_user_model.objects.create_superuser(username="portfolio-owner")
    bootstrap_owner(actor=owner)
    repo = Repository.objects.create(external_id=1, name="fixture/a")
    issue = Issue.objects.create(provider=repo.provider, external_id=10, repository=repo, number=1,
        title="Estimate", state="open", remote_updated_at=timezone.now(), observed_at=timezone.now(), payload_digest="a"*64)
    graph = dependency_graph.capture(actor=owner, expected_number=0, command_id=uuid4(), coverage=[], edges=[])
    state = OwnerState.objects.get(pk=1)
    principal = FixturePrincipal(owner.pk, state.epoch, state.context_namespace)
    fixture = PortfolioFixtureProvider(principal)
    _initialize(fixture)
    other = DependencyFixtureProvider(principal)
    _initialize(other)
    tools = _rpc(fixture, "tools/list")["result"]["tools"]
    manifest = _rpc(fixture, "tools/call", {"name": "arthexis_operation_catalog", "arguments": {}})["result"]["structuredContent"]
    assert {op["id"]: op["input_schema"] for op in manifest["operations"]} == {tool["name"]: tool["inputSchema"] for tool in tools}
    client = Client()
    client.force_login(owner)
    url = reverse("admin:demand_portfoliosnapshot_operations")

    def rpc(name, args):
        return _rpc(fixture, "tools/call", {"name": name, "arguments": args})

    def approve(name, args):
        data = {"operation": name, "arguments": json.dumps(args)}
        preview = client.post(url, data)
        assert preview.status_code == 200
        response = client.post(url, {**data, "confirm": "on", "approve_only": "on",
                                     "approval_digest": preview.context["form"].initial["approval_digest"]})
        assert response.status_code == 200
        return json.loads(response.context["result"])["approval_id"]

    name = "arthexis_portfolio_policy_revise"
    policy = {"weights": dict.fromkeys(portfolio.FACTORS, 0), "x_axis": "effort", "y_axis": "value"}
    policy["weights"]["value"] = 100
    args = {"expected_number": 0, "command_id": str(uuid4()), "document": policy}
    assert rpc(name, args)["error"]["code"] == -32001
    assert _rpc(other, "tools/call", {"name": name, "arguments": args})["error"]["code"] == -32602
    approval = approve(name, args)
    result = rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"]
    name = "arthexis_portfolio_capture"
    args = {"expected_number": 0, "graph_id": graph["snapshot_id"], "policy_id": result["policy_id"],
            "command_id": str(uuid4()), "assessments": []}
    approval = approve(name, args)
    assert PortfolioSnapshot.objects.count() == 0
    assert rpc(name, {**args, "expected_number": 1, "approval_id": approval})["error"]["code"] == -32001
    result = rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"]
    assert rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"] == result
    query = {"snapshot_id": result["snapshot_id"], "section": "repositories", "offset": 0, "limit": 30}
    manual = client.post(url, {"operation": "arthexis_portfolio_inspect", "arguments": json.dumps(query)})
    assert json.loads(manual.context["result"]) == rpc("arthexis_portfolio_inspect", query)["result"]["structuredContent"]
    assert not result["analysis_consumption_verified"]
    assert client.post(reverse("admin:demand_portfoliosnapshot_add"), {"number": 2}).status_code == 403

    name = "arthexis_portfolio_effort_revise"
    args = {"snapshot_id": result["snapshot_id"], "kind": "issue", "native_id": issue.pk,
            "expected_number": 0, "effort_minutes": 90, "readiness": "ready",
            "reason": "Owner-reviewed estimate", "command_id": str(uuid4())}
    assert rpc(name, args)["error"]["code"] == -32001
    approval = approve(name, args)
    assert PortfolioWorkEstimate.objects.count() == 0
    assert rpc(name, {**args, "effort_minutes": 91, "approval_id": approval})["error"]["code"] == -32001
    estimate = rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"]
    assert rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"] == estimate
    assert PortfolioWorkEstimate.objects.count() == 1
    query = {"snapshot_id": result["snapshot_id"], "offset": 0, "limit": 20, "through_id": estimate["estimate_id"]}
    manual = client.post(url, {"operation": "arthexis_portfolio_candidates", "arguments": json.dumps(query)})
    candidates = rpc("arthexis_portfolio_candidates", query)["result"]["structuredContent"]
    assert json.loads(manual.context["result"]) == candidates
    assert candidates["effort_total"] == 90
    assert candidates["items"][0]["action"] == "implement_issue"

    name = "arthexis_portfolio_policy_revise_visual"
    args = {"expected_number": 1, "command_id": str(uuid4()),
            "document": {**policy, "visual": {"size": "effort", "color": "lifecycle", "shape": "assessment"}}}
    approval = approve(name, args)
    tampered = {**args, "document": {**args["document"], "visual": {**args["document"]["visual"], "size": "value"}}}
    assert rpc(name, {**tampered, "approval_id": approval})["error"]["code"] == -32001
    visual = rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"]
    assert visual["document"] == args["document"]
    assert rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"] == visual

    name = "arthexis_portfolio_policy_revise_regions"
    args = {"expected_number": 2, "command_id": str(uuid4()),
            "document": {**visual["document"], "regions": {"x_split": 35, "y_split": 70,
                "labels": ["Explore", "Defer", "Accelerate", "Invest"]}}}
    approval = approve(name, args)
    changed = {**args, "document": {**args["document"], "regions": {**args["document"]["regions"], "x_split": 36}}}
    assert rpc(name, {**changed, "approval_id": approval})["error"]["code"] == -32001
    region = rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"]
    assert region["document"] == args["document"]


def test_generated_catalog_budget_does_not_expand_configuration_limit():
    from apps.configuration.codec import ConfigurationError, canonical_json
    from apps.integrations.operations import catalog_json
    payload = [0] * 4096
    with pytest.raises(ConfigurationError):
        canonical_json(payload)
    assert json.loads(catalog_json(payload)) == payload
    with pytest.raises(ConfigurationError):
        catalog_json([0] * 8192)
