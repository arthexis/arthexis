import json
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.test import Client
from django.urls import reverse

from apps.configuration.codec import ConfigurationError, digest
from apps.demand import dependency_graph, portfolio as planning, portfolio_energy_funding as funding
from apps.energy.models import CustomerAccount
from apps.governance.models import OwnerState
from tests.apps.energy.test_allocation import portfolio
from tests.apps.energy.test_consumption import evidence, enabled

pytestmark = pytest.mark.django_db


@pytest.fixture
def scenario(portfolio):
    owner, account, _, _ = portfolio
    graph = dependency_graph.capture(actor=owner, expected_number=0, command_id=uuid4(), coverage=[], edges=[])
    policy = {"weights": dict.fromkeys(planning.FACTORS, 0), "x_axis": "effort", "y_axis": "value"}
    policy["weights"]["value"] = 100
    p = planning.revise_policy(actor=owner, expected_number=0, command_id=uuid4(), document=policy)
    snap = planning.capture(actor=owner, expected_number=0, graph_id=graph["snapshot_id"],
                             policy_id=p["policy_id"], command_id=uuid4(), assessments=[])
    return owner, dict(snapshot_id=snap["snapshot_id"],
        account_costs=[dict(account_id=account.pk, cost_reference="fixture:supply",
                            supply_price_units=30000, unpaid_supply_cents=1000)],
        cash=dict(settled_unspent_cash=18000, refund_reserve=1000,
                  other_obligations=2000, prior_commitments=1000),
        infrastructure=[dict(reference="fixture:host", category="hosting", unpaid_cents=10000)])


def test_supply_and_cash_are_distinct(scenario):
    owner, args = scenario
    result = funding.preview(actor=owner, **args)
    line = result["account_costs"][0]
    # 40 issued minus 25 provisionally allocated = 15 kWh exposed.
    # The 4 reversal-reserved kWh are not yet cancelled.
    assert line["delivery_exposure_units"] == 150000
    assert line["future_supply_cents"] == 4500
    assert line["total_supply_reserve_cents"] == 5500
    assert result["cash"]["energy_delivery_reserve"] == 5500
    assert result["available_cents"] == 8500
    assert result["funding_ceiling_cents"] == 8500
    assert result["funding_gap_cents"] == 1500
    assert result["coverage_bp"] == 8500
    assert not result["evidence_verified"] and not result["spending_authorized"]
    assert result["digest"] == digest({k: v for k, v in result.items() if k != "digest"})
    assert CustomerAccount.objects.get().balance_kwh == 40


def test_missing_cost_and_scope(scenario):
    owner, args = scenario
    args["account_costs"][0]["supply_price_units"] = None
    result = funding.preview(actor=owner, **args)
    assert result["cash"]["energy_delivery_reserve"] is None
    assert result["funding_ceiling_cents"] is None
    assert result["missing"] == ["energy_delivery_reserve"]
    args["account_costs"].append(dict(args["account_costs"][0]))
    with pytest.raises(ConfigurationError, match="Unique"):
        funding.preview(actor=owner, **args)
    args["account_costs"].pop()
    CustomerAccount.objects.create(key="omitted", name="Omitted", active=False)
    with pytest.raises(ConfigurationError, match="every local"):
        funding.preview(actor=owner, **args)


def test_adapter_parity_and_owner(scenario, django_user_model):
    from io import StringIO
    from django.core.management import call_command
    from apps.integrations.product_fixture import PortfolioFixtureProvider
    from apps.integrations.provider import FixturePrincipal
    from tests.apps.integrations.test_context import _initialize, _rpc

    owner, args = scenario
    expected = funding.preview(actor=owner, **args)
    state = OwnerState.objects.get(pk=1)
    provider = PortfolioFixtureProvider(FixturePrincipal(owner.pk, state.epoch, state.context_namespace))
    _initialize(provider)
    name = "arthexis_portfolio_energy_funding_preview"
    reply = _rpc(provider, "tools/call", {"name": name, "arguments": args})
    assert reply["result"]["structuredContent"] == expected
    client = Client()
    client.force_login(owner)
    response = client.post(reverse("admin:demand_portfoliosnapshot_operations"),
                           {"operation": name, "arguments": json.dumps(args)})
    assert json.loads(response.context["result"]) == expected
    out = StringIO()
    call_command("portfolio", name, arguments=json.dumps(args), owner_id=owner.pk,
                 owner_epoch=state.epoch, confirm_local_operator=True, stdout=out)
    assert json.loads(out.getvalue()) == expected
    other = django_user_model.objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        funding.preview(actor=other, **args)
