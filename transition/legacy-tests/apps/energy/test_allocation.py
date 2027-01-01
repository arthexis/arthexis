import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.configuration.codec import digest
from apps.energy import allocation, consumption, purchases, reversals, payment_evidence
from apps.energy.models import CustomerAccount, EnergyTariff, LedgerEntry
from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict
from tests.apps.energy.test_consumption import evidence, enabled, bind
from tests.apps.energy.test_payment_evidence import KEY, signed

pytestmark = pytest.mark.django_db


def buy(owner, account, tariff, payment_id, when):
    with patch("django.utils.timezone.now", return_value=when):
        return purchases.record(actor=owner, account_id=account.pk, tariff_id=tariff.pk,
            price_units=50000, energy_units=200000, amount_cents=10000,
            provider="fixture", merchant="merchant-1", payment_id=payment_id,
            evidence_digest="a"*64, command_id=uuid4())


@pytest.fixture
def portfolio(evidence, enabled, settings):
    settings.ENERGY_PURCHASE_FIXTURE_ENABLED = True
    settings.ENERGY_PAYMENT_EVIDENCE_FIXTURE_ENABLED = True
    settings.ENERGY_PAYMENT_EVIDENCE_FIXTURE_KEYS = {("fixture", "merchant-1"): KEY}
    account = CustomerAccount.objects.get()
    tariff = EnergyTariff.objects.create(code="fixture", price_mxn_per_kwh=Decimal("5"))
    account.tariff = tariff
    account.save(update_fields=["tariff"])
    owner = evidence["actor"]
    now = timezone.now()
    first = buy(owner, account, tariff, "first", now-timedelta(minutes=4))
    second = buy(owner, account, tariff, "second", now-timedelta(minutes=3))
    stmt = dict(provider="fixture", merchant="merchant-1", payment_id="first",
        purchase_binding=payment_evidence.purchase_binding(first), currency="MXN",
        status="partially_reversed", observed_at=int(now.timestamp()),
        captured_cents=10000, refunded_cents=2000, charged_back_cents=0)
    reversals.record(actor=owner, purchase_id=first["receipt_id"], expected_previous_id=None,
        statement=stmt, signature=signed(stmt), command_id=uuid4())
    evidence["report"]["energy_units"] = 250000
    consumption.record(**bind(evidence))
    return owner, account, first, second


def test_fifo_with_reserved_reversal(portfolio):
    owner, account, first, second = portfolio
    result = allocation.preview(actor=owner, account_id=account.pk)
    assert result["issued_units"] == 400000
    assert result["reserved_reversal_units"] == 40000
    assert result["allocated_units"] == 250000
    assert result["remaining_units"] == 110000
    assert result["unallocated_units"] == 0
    assert result["net_posted_cents"] == 18000
    assert result["remaining_face_value_cents_ceiling"] == 5500
    assert result["sessions"][0]["allocations"] == [
        {"purchase_id": first["receipt_id"], "energy_units": 160000},
        {"purchase_id": second["receipt_id"], "energy_units": 90000}]
    assert result["delivery_reserve_cents"] is result["spendable_cash_cents"] is None
    assert not result["coverage_verified"] and not result["spending_authorized"]
    assert result["digest"] == digest({k: v for k, v in result.items() if k != "digest"})
    assert allocation.preview(actor=owner, account_id=account.pk) == result
    assert CustomerAccount.objects.get().balance_kwh == 40
    assert LedgerEntry.objects.count() == 3


def test_time_boundary_and_nonexact_reversal():
    lots = [dict(purchase_id=1, issued_at=10, issued_units=100, reserved_reversal_units=None),
            dict(purchase_id=2, issued_at=20, issued_units=100, reserved_reversal_units=20)]
    sessions = [dict(ended_at=20, energy_units=60), dict(ended_at=21, energy_units=100)]
    result = allocation._calculate(lots, sessions)
    assert lots[0]["blocked_units"] == 100
    assert result[0]["unallocated_units"] == 60
    assert result[1]["unallocated_units"] == 20
    assert result[1]["allocations"] == [{"purchase_id": 2, "energy_units": 80}]


def test_preview_adapters_and_legacy_fence(portfolio, django_user_model):
    from apps.integrations.product_fixture import EnergyFixtureProvider
    from apps.integrations.provider import FixturePrincipal
    from tests.apps.integrations.test_context import _initialize, _rpc

    owner, account, _, _ = portfolio
    expected = allocation.preview(actor=owner, account_id=account.pk)
    state = OwnerState.objects.get(pk=1)
    provider = EnergyFixtureProvider(FixturePrincipal(owner.pk, state.epoch, state.context_namespace))
    _initialize(provider)
    operation = "arthexis_energy_allocation_preview"
    args = {"account_id": account.pk}
    reply = _rpc(provider, "tools/call", {"name": operation, "arguments": args})
    assert reply["result"]["structuredContent"] == expected
    client = Client()
    client.force_login(owner)
    response = client.post(reverse("admin:energy_energypurchasereceipt_operations"),
                           {"operation": operation, "arguments": json.dumps(args)})
    assert json.loads(response.context["result"]) == expected
    other = django_user_model.objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        allocation.preview(actor=other, account_id=account.pk)
    LedgerEntry.objects.create(account=account, delta_kwh=0, source="legacy", amount_mxn=0)
    with pytest.raises(GovernanceConflict, match="unclassified"):
        allocation.preview(actor=owner, account_id=account.pk)
