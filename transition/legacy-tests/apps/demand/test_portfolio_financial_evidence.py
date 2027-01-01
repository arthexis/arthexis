import hashlib
import hmac
import json
from copy import deepcopy

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.demand import portfolio_financial_evidence as financial, portfolio_energy_funding as funding
from apps.governance.models import OwnerState
from tests.apps.demand.test_portfolio_energy_funding import scenario
from tests.apps.energy.test_allocation import portfolio
from tests.apps.energy.test_consumption import evidence, enabled

pytestmark = pytest.mark.django_db
CASH_KEY = b"cash-fixture-" * 3
COST_KEY = b"cost-fixture-" * 3


def sign(role, statement, key):
    message = ("arthexis.financial.fixture." + role + ".v1\n" + canonical_json(statement)).encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def bind(owner, args):
    result = funding.preview(actor=owner, **{k: args[k] for k in
        ("snapshot_id", "account_costs", "cash", "infrastructure")})
    now = int(timezone.now().timestamp())
    common = dict(pool="fixture-pool", namespace=str(OwnerState.objects.get().context_namespace),
                  snapshot_digest=result["snapshot_digest"], currency="MXN", as_of=now, observed_at=now)
    args["cash_statement"] = dict(common, provider="cash-fixture", reference="cash-1",
                                  payload_digest=digest(args["cash"]))
    args["cost_statement"] = dict(common, provider="cost-fixture", reference="cost-1",
        payload_digest=digest({"account_costs": args["account_costs"], "infrastructure": args["infrastructure"],
            "allocations": [{"account_id": line["account_id"], "digest": line["allocation_digest"]}
                            for line in result["account_costs"]]}))
    for role, key in (("cash", CASH_KEY), ("cost", COST_KEY)):
        args[role+"_signature"] = sign(role, args[role+"_statement"], key)
    return args


@pytest.fixture
def signed_scenario(scenario, settings):
    owner, args = scenario
    settings.PORTFOLIO_FINANCIAL_FIXTURE_ENABLED = True
    settings.PORTFOLIO_FINANCIAL_FIXTURE_KEYS = {
        ("cash", "cash-fixture", "fixture-pool"): CASH_KEY,
        ("cost", "cost-fixture", "fixture-pool"): COST_KEY}
    return owner, bind(owner, args)


def test_authenticated_and_advisory(signed_scenario):
    owner, args = signed_scenario
    result = financial.preview(actor=owner, **args)
    assert result["fixture_signatures_verified"] is True
    assert not result["evidence_verified"] and not result["spending_authorized"]
    assert result["funding_ceiling_cents"] == 8500
    assert result["digest"] == digest({k: v for k, v in result.items() if k != "digest"})
    assert financial.preview(actor=owner, **args) == result


def test_reject_tampering_and_stale_evidence(signed_scenario):
    owner, args = signed_scenario
    for role in ("cash", "cost"):
        bad = deepcopy(args)
        bad[role+"_signature"] = "0"*64
        with pytest.raises(ConfigurationError, match="authentication"):
            financial.preview(actor=owner, **bad)
    bad = deepcopy(args)
    bad["cash"]["settled_unspent_cash"] += 1
    with pytest.raises(ConfigurationError, match="bind"):
        financial.preview(actor=owner, **bad)
    bad = deepcopy(args)
    bad["cost_statement"]["as_of"] -= 400
    bad["cost_signature"] = sign("cost", bad["cost_statement"], COST_KEY)
    with pytest.raises(ConfigurationError, match="stale"):
        financial.preview(actor=owner, **bad)


def test_scope_and_duplicate_cost(signed_scenario, django_user_model, settings):
    owner, args = signed_scenario
    other = django_user_model.objects.create_superuser(username="not-owner")
    with pytest.raises(PermissionDenied):
        financial.preview(actor=other, **args)
    bad = deepcopy(args)
    bad["infrastructure"][0]["reference"] = bad["account_costs"][0]["cost_reference"]
    with pytest.raises(ConfigurationError, match="disjoint"):
        financial.preview(actor=owner, **bind(owner, bad))
    settings.PORTFOLIO_FINANCIAL_FIXTURE_ENABLED = False
    with pytest.raises(ConfigurationError, match="disabled"):
        financial.preview(actor=owner, **args)


def test_adapter_parity(signed_scenario):
    from io import StringIO
    from django.core.management import call_command
    from django.test import Client
    from django.urls import reverse
    from apps.integrations.product_fixture import PortfolioFixtureProvider
    from apps.integrations.provider import FixturePrincipal
    from tests.apps.integrations.test_context import _initialize, _rpc

    owner, args = signed_scenario
    expected = financial.preview(actor=owner, **args)
    state = OwnerState.objects.get(pk=1)
    provider = PortfolioFixtureProvider(FixturePrincipal(owner.pk, state.epoch, state.context_namespace))
    _initialize(provider)
    name = "arthexis_portfolio_financial_evidence_preview"
    result = _rpc(provider, "tools/call", {"name": name, "arguments": args})
    assert result["result"]["structuredContent"] == expected
    manifest = _rpc(provider, "tools/call", {"name": "arthexis_operation_catalog", "arguments": {}})
    assert name in {op["id"] for op in manifest["result"]["structuredContent"]["operations"]}
    client = Client()
    client.force_login(owner)
    response = client.post(reverse("admin:demand_portfoliosnapshot_operations"),
                           {"operation": name, "arguments": json.dumps(args)})
    assert json.loads(response.context["result"]) == expected
    out = StringIO()
    call_command("portfolio", name, arguments=json.dumps(args), owner_id=owner.pk,
                 owner_epoch=state.epoch, confirm_local_operator=True, stdout=out)
    assert json.loads(out.getvalue()) == expected


def test_cutoff_and_distinct_authority(signed_scenario, settings):
    owner, args = signed_scenario
    bad = deepcopy(args)
    bad["cash_statement"]["as_of"] -= 1
    bad["cash_signature"] = sign("cash", bad["cash_statement"], CASH_KEY)
    with pytest.raises(ConfigurationError, match="common cash pool/cutoff"):
        financial.preview(actor=owner, **bad)
    settings.PORTFOLIO_FINANCIAL_FIXTURE_KEYS = {
        ("cash", "cash-fixture", "fixture-pool"): CASH_KEY,
        ("cost", "cost-fixture", "fixture-pool"): CASH_KEY}
    bad = deepcopy(args)
    bad["cost_signature"] = sign("cost", bad["cost_statement"], CASH_KEY)
    with pytest.raises(ConfigurationError, match="Distinct"):
        financial.preview(actor=owner, **bad)
