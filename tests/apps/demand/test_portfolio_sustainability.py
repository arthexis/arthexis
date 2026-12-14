import json
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse
from django.core.exceptions import PermissionDenied

from apps.configuration.codec import ConfigurationError, digest
from apps.demand import dependency_graph, portfolio, portfolio_sustainability as funding
from apps.governance.models import OwnerState
from apps.governance.services import bootstrap_owner
from apps.integrations.product_fixture import PortfolioFixtureProvider
from apps.integrations.provider import FixturePrincipal
from tests.apps.integrations.test_context import _initialize, _rpc


def scenario():
    return {
        "cash": dict(zip(funding.CASH_FIELDS, (600000, 250000, 25000, 50000, 25000))),
        "infrastructure": [
            {"reference": "fixture:hosting", "category": "hosting", "unpaid_cents": 150000},
            {"reference": "fixture:compute", "category": "compute", "unpaid_cents": 50000},
        ],
    }


def test_exact_cash_and_reserves():
    args = scenario()
    result = funding.evaluate(**args)
    assert result["available_cents"] == 250000
    assert result["funding_ceiling_cents"] == 200000
    assert result["coverage_bp"] == 12500
    assert result["funding_gap_cents"] == 0
    args["cash"]["settled_unspent_cash"] = 300000
    result = funding.evaluate(**args)
    assert result["available_cents"] == 0
    assert result["reserve_shortfall_cents"] == 50000
    assert result["funding_gap_cents"] == 200000
    args["cash"]["refund_reserve"] = None
    result = funding.evaluate(**args)
    assert result["funding_ceiling_cents"] is None
    assert result["coverage_bp"] is None
    assert result["missing"] == ["refund_reserve"]


def test_invalid_and_zero_due():
    args = scenario()
    for invalid in (-1, True, 1.0, funding.MAX_CENTS + 1):
        args["cash"]["settled_unspent_cash"] = invalid
        with pytest.raises(ConfigurationError):
            funding.evaluate(**args)
    args = scenario()
    args["infrastructure"].append(args["infrastructure"][0])
    with pytest.raises(ConfigurationError):
        funding.evaluate(**args)
    args = scenario()
    for line in args["infrastructure"]:
        line["unpaid_cents"] = 0
    result = funding.evaluate(**args)
    assert result["coverage_bp"] is None
    assert result["funding_ceiling_cents"] == 0


@pytest.mark.django_db
def test_owner_sealed_snapshot_and_adapter_parity(django_user_model):
    from io import StringIO
    from django.core.management import call_command

    owner = django_user_model.objects.create_superuser(username="funding-owner")
    other = django_user_model.objects.create_superuser(username="other-owner")
    bootstrap_owner(actor=owner)
    graph = dependency_graph.capture(actor=owner, expected_number=0, command_id=uuid4(), coverage=[], edges=[])
    policy = {"weights": dict.fromkeys(portfolio.FACTORS, 0), "x_axis": "effort", "y_axis": "value"}
    policy["weights"]["value"] = 100
    p = portfolio.revise_policy(actor=owner, expected_number=0, command_id=uuid4(), document=policy)
    snap = portfolio.capture(actor=owner, expected_number=0, graph_id=graph["snapshot_id"],
                             policy_id=p["policy_id"], command_id=uuid4(), assessments=[])
    args = {"snapshot_id": snap["snapshot_id"], **scenario()}
    with pytest.raises(PermissionDenied):
        funding.preview(actor=other, **args)
    result = funding.preview(actor=owner, **args)
    assert result["digest"] == digest({k: v for k, v in result.items() if k != "digest"})
    assert not result["evidence_verified"] and not result["spending_authorized"]
    state = OwnerState.objects.get(pk=1)
    provider = PortfolioFixtureProvider(FixturePrincipal(owner.pk, state.epoch, state.context_namespace))
    _initialize(provider)
    operation = "arthexis_portfolio_sustainability_preview"
    remote = _rpc(provider, "tools/call", {"name": operation, "arguments": args})
    assert remote["result"]["structuredContent"] == result
    client = Client()
    client.force_login(owner)
    manual = client.post(reverse("admin:demand_portfoliosnapshot_operations"),
                         {"operation": operation, "arguments": json.dumps(args)})
    assert json.loads(manual.context["result"]) == result
    out = StringIO()
    call_command("portfolio", operation, arguments=json.dumps(args), owner_id=owner.pk,
                 owner_epoch=state.epoch, confirm_local_operator=True, stdout=out)
    assert json.loads(out.getvalue()) == result
    args["infrastructure"].reverse()
    assert funding.preview(actor=owner, **args) == result
