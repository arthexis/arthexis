import json
from io import StringIO
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.demand import dependency_graph as graph, portfolio, portfolio_census, portfolio_scope, products
from apps.demand import portfolio_candidates, portfolio_effort, strategic_links, strategy, workspace
from apps.demand.models import Issue, IssueLink, ProductRevision, Repository
from apps.governance.models import OwnerState
from apps.integrations.product_fixture import PortfolioScopeFixtureProvider
from apps.integrations.provider import FixturePrincipal
from tests.apps.integrations.test_context import _initialize, _rpc
from tests.apps.demand.test_strategy import _args
from tests.apps.demand.test_workspace import make_request, reserve, setup, version

pytestmark = pytest.mark.django_db


def test_historical_scope_and_capacity(setup):
    owner, _, _ = setup
    request, _ = make_request(setup)
    other, _ = make_request(setup)
    reservation = reserve(owner, request)
    reserve(owner, other)
    repo = Repository.objects.create(external_id=77, name="fixture/product")
    issue = Issue.objects.create(provider=repo.provider, repository=repo, external_id=101,
        number=1, title="Fixture work", state="open", remote_updated_at=timezone.now(),
        observed_at=timezone.now(), payload_digest="a"*64)
    IssueLink.objects.create(demand=request, issue=issue)
    products.revise(actor=owner, key="service", expected_revision=0, name="Service",
        lifecycle="active", components=[{"key": "core", "repository_id": repo.pk}], metadata={}, command_id=uuid4())
    initiative = strategy.revise(**_args(owner, "initiative", "initiative"))
    investment = strategy.revise(**_args(owner, "investment", "investment", initiative["item_id"]))
    strategy.revise(**{**_args(owner, "feature", "feature", investment["item_id"]),
        "product_revision_ids": [ProductRevision.objects.get(product__key="service").pk]})
    strategic_links.replace(actor=owner, key="feature", revision=1, expected_link_revision=0,
        links=[{"kind": "demand", "target_id": request.pk}], reason="Request", command_id=uuid4())
    base = graph.capture(actor=owner, expected_number=0, command_id=uuid4(), coverage=[], edges=[])
    policy_doc = {"weights": dict.fromkeys(portfolio.FACTORS, 0), "x_axis": "effort", "y_axis": "value"}
    policy_doc["weights"]["value"] = 100
    policy = portfolio.revise_policy(actor=owner, expected_number=0, command_id=uuid4(), document=policy_doc)
    args = dict(actor=owner, expected_number=0, graph_id=base["snapshot_id"], policy_id=policy["policy_id"],
                command_id=uuid4(), assessments=[])
    before = portfolio.capture(**args)
    query = dict(actor=owner, snapshot_id=before["snapshot_id"], item_id=investment["item_id"])
    scope = portfolio_scope.drilldown(**query)
    kinds = {r["kind"] for r in scope["items"]}
    assert {"initiative", "investment", "feature", "product_revision", "component", "repository", "demand", "issue"} <= kinds
    capacity = portfolio_scope.capacity(**query)
    assert capacity["workspace_evidence"]["active"] == 2
    assert capacity["workspace_evidence"]["available"] == 1
    assert capacity["linked_active_count"] == 1 and capacity["other_active_count"] == 1
    assert capacity["switching_cost_minutes"] is None
    assert capacity["workspace_evidence"]["observed_context_changes"] == 1
    estimate = portfolio_effort.revise(actor=owner, snapshot_id=before["snapshot_id"], kind="issue",
        native_id=issue.pk, expected_number=0, effort_minutes=90, readiness="ready",
        reason="Planning", command_id=uuid4())
    candidates = portfolio_candidates.candidates(actor=owner, snapshot_id=before["snapshot_id"],
        through_id=estimate["estimate_id"])
    candidate = candidates["items"][0]
    assert candidate["capacity_context"] == "existing_context" and candidate["available_slots"] == 1
    assert candidate["investment_ids"] == [investment["item_id"]]
    assert candidate["other_active_contexts"] == 1 and candidate["switching_cost_minutes"] is None

    workspace.release(actor=owner, reservation_id=reservation.pk, expected_version=version(owner), reason="Completed")
    strategic_links.replace(actor=owner, key="feature", revision=1, expected_link_revision=1,
        links=[], reason="Supersede request", command_id=uuid4())
    assert portfolio_scope.drilldown(**query) == scope
    assert portfolio_scope.capacity(**query) == capacity
    assert portfolio.capture(**args) == before
    repo.enabled = False
    repo.save(update_fields=["enabled"])
    latest = graph.capture(actor=owner, expected_number=1, command_id=uuid4(), coverage=[], edges=[])
    after = portfolio.capture(**{**args, "expected_number": 1, "graph_id": latest["snapshot_id"], "command_id": uuid4()})
    changed = portfolio_scope.compare(actor=owner, before_id=before["snapshot_id"],
        after_id=after["snapshot_id"], section="repositories")
    assert changed["items"][0]["status"] == "changed"
    client = Client()
    client.force_login(owner)
    page = client.get(reverse("admin:demand_portfoliosnapshot_map"), {"snapshot_id": after["snapshot_id"],
        "item_id": investment["item_id"], "compare_before_id": before["snapshot_id"], "compare_section": "repositories"})
    assert page.status_code == 200 and b"Snapshot comparison" in page.content and b"Captured workstream capacity" not in page.content
    response = client.get(reverse("admin:demand_portfoliopolicy_operations"))
    assert response.status_code == 200
    state = OwnerState.objects.get(pk=1)
    fixture = PortfolioScopeFixtureProvider(FixturePrincipal(owner.pk, state.epoch, state.context_namespace))
    _initialize(fixture)
    rpc_args = {"snapshot_id": before["snapshot_id"], "item_id": investment["item_id"], "offset": 0, "limit": 30}
    name = "arthexis_portfolio_scope_drilldown"
    manual = client.post(reverse("admin:demand_portfoliopolicy_operations"),
                         {"operation": name, "arguments": json.dumps(rpc_args)})
    remote = _rpc(fixture, "tools/call", {"name": name, "arguments": rpc_args})["result"]["structuredContent"]
    assert json.loads(manual.context["result"]) == remote == scope
    out = StringIO()
    cli = dict(owner_id=owner.pk, owner_epoch=state.epoch, confirm_local_operator=True,
               arguments=json.dumps(rpc_args), stdout=out)
    retired = "arthexis_portfolio_scope_capacity"
    assert retired not in {tool["name"] for tool in _rpc(fixture, "tools/list")["result"]["tools"]}
    assert _rpc(fixture, "tools/call", {"name": retired, "arguments": {
        "snapshot_id": rpc_args["snapshot_id"], "item_id": rpc_args["item_id"]}})["error"]["code"] == -32602
    for operation in (retired, "arthexis_portfolio_rank", "arthexis_portfolio_candidates"):
        with pytest.raises(CommandError):
            call_command("portfolio", operation, **cli)
    call_command("portfolio", name, **cli)
    assert json.loads(out.getvalue()) == scope
    with pytest.raises(CommandError):
        call_command("portfolio", name, **{**cli, "owner_epoch": state.epoch+1})
    with pytest.raises(CommandError):
        call_command("portfolio", name, **{**cli, "confirm_local_operator": False})
    with pytest.raises(CommandError):
        call_command("portfolio", "arthexis_portfolio_capture", **cli)
    with pytest.raises(CommandError):
        call_command("portfolio", "arthexis_dependency_list", **cli)

    census_id = str(uuid4())
    entries = [{"provider": repo.provider, "external_id": repo.external_id, "name": repo.name, "status": "included",
        "reason": "Source fixture", "expected_issues": 1, "expected_pulls": 0,
        "source_membership_digest": graph._seal("portfolio-source-work-v1", [{"kind": "issue", "external_id": 999}]),
        "source_observed_at": timezone.now().isoformat().replace("+00:00", "Z")}]
    portfolio_census.append(actor=owner, census_id=census_id, snapshot_id=before["snapshot_id"],
        number=1, expected_total=1, final=True, previous_digest=portfolio_census.ZERO, entries=entries, command_id=uuid4())
    proof = portfolio_census.inspect(actor=owner, census_id=census_id)
    assert proof["fixture_work_counts_reconciled"]
    assert not proof["fixture_work_identities_reconciled"]
    assert proof["items"][0]["source_membership_status"] == "mismatch"
