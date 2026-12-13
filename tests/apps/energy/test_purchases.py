from decimal import Decimal
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.test import override_settings

from apps.configuration.codec import ConfigurationError
from apps.energy import purchases
from apps.energy.models import CustomerAccount, EnergyTariff, EnergyPurchaseReceipt, LedgerEntry
from apps.governance.services import bootstrap_owner, GovernanceConflict

pytestmark = pytest.mark.django_db


@pytest.fixture
def purchase(django_user_model):
    owner = django_user_model.objects.create_superuser(username="purchase-owner")
    bootstrap_owner(actor=owner)
    tariff = EnergyTariff.objects.create(code="fixture", price_mxn_per_kwh=Decimal("5.0000"))
    account = CustomerAccount.objects.create(key="fixture", name="Fixture", tariff=tariff)
    return dict(actor=owner, account_id=account.pk, tariff_id=tariff.pk,
                price_units=50000, energy_units=200000, amount_cents=10000,
                provider="fixture", merchant="merchant-1", payment_id="payment-1",
                evidence_digest="a"*64, command_id=uuid4())


def test_disabled_by_default(purchase):
    with pytest.raises(ConfigurationError, match="disabled"):
        purchases.record(**purchase)
    assert not LedgerEntry.objects.exists()


@override_settings(ENERGY_PURCHASE_FIXTURE_ENABLED=True)
def test_atomic_receipt_and_replay(purchase):
    receipt = purchases.record(**purchase)
    assert receipt["amount_cents"] == 10000
    assert not receipt["payment_provider_verified"]
    assert receipt["verification"] == "owner_attested_settlement"
    assert purchases.record(**purchase) == receipt
    assert purchases.inspect(actor=purchase["actor"], receipt_id=receipt["receipt_id"]) == receipt
    assert CustomerAccount.objects.get(pk=purchase["account_id"]).balance_kwh == Decimal("20.0000")
    assert LedgerEntry.objects.count() == EnergyPurchaseReceipt.objects.count() == 1
    assert LedgerEntry.objects.get().amount_mxn == Decimal("100.00")
    with pytest.raises(GovernanceConflict):
        purchases.record(**{**purchase, "command_id": uuid4()})
    with pytest.raises(GovernanceConflict):
        purchases.record(**{**purchase, "evidence_digest": "b"*64})
    with pytest.raises(ConfigurationError):
        EnergyPurchaseReceipt.objects.all().update(digest="b"*64)
    LedgerEntry.objects.all().update(amount_mxn=Decimal("99"))
    with pytest.raises(GovernanceConflict):
        purchases.inspect(actor=purchase["actor"], receipt_id=receipt["receipt_id"])


@override_settings(ENERGY_PURCHASE_FIXTURE_ENABLED=True)
def test_reject_invalid_price_authority_and_stale_quote(purchase, django_user_model):
    for change in ({"amount_cents": 9999}, {"energy_units": True}, {"evidence_digest": "fake"}):
        with pytest.raises(ConfigurationError):
            purchases.record(**{**purchase, **change})
    other = django_user_model.objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        purchases.record(**{**purchase, "actor": other})
    EnergyTariff.objects.filter(pk=purchase["tariff_id"]).update(price_mxn_per_kwh=Decimal("6"))
    with pytest.raises(GovernanceConflict):
        purchases.record(**purchase)
    assert not LedgerEntry.objects.exists()
    assert CustomerAccount.objects.get(pk=purchase["account_id"]).balance_kwh == 0


@override_settings(ENERGY_PURCHASE_FIXTURE_ENABLED=True)
def test_admin_mcp_approval_parity(purchase):
    import json
    from django.test import Client
    from django.urls import reverse
    from apps.governance.models import OwnerState
    from apps.integrations.product_fixture import EnergyFixtureProvider
    from apps.integrations.provider import FixturePrincipal
    from tests.apps.integrations.test_context import _initialize, _rpc

    owner = purchase["actor"]
    state = OwnerState.objects.get(pk=1)
    fixture = EnergyFixtureProvider(FixturePrincipal(owner.pk, state.epoch, state.context_namespace))
    _initialize(fixture)
    args = {key: value for key, value in purchase.items() if key != "actor"}
    args["command_id"] = str(args["command_id"])
    name = "arthexis_energy_purchase_record"
    def rpc(name, arguments):
        return _rpc(fixture, "tools/call", {"name": name, "arguments": arguments})
    assert rpc(name, args)["error"]["code"] == -32001
    client = Client()
    client.force_login(owner)
    url = reverse("admin:energy_energypurchasereceipt_operations")
    form = {"operation": name, "arguments": json.dumps(args)}
    preview = client.post(url, form)
    assert preview.status_code == 200
    confirmed = client.post(url, {**form, "confirm": "on", "approve_only": "on",
                                   "approval_digest": preview.context["form"].initial["approval_digest"]})
    assert confirmed.status_code == 200
    approval_id = json.loads(confirmed.context["result"])["approval_id"]
    assert not LedgerEntry.objects.exists()
    assert rpc(name, {**args, "evidence_digest": "c"*64, "approval_id": approval_id})["error"]["code"] == -32001
    result = rpc(name, {**args, "approval_id": approval_id})["result"]["structuredContent"]
    read_args = {"receipt_id": result["receipt_id"]}
    read = "arthexis_energy_purchase_inspect"
    assert rpc(read, read_args)["result"]["structuredContent"] == result
    manual = client.post(url, {"operation": read, "arguments": json.dumps(read_args)})
    assert json.loads(manual.context["result"]) == result
    assert LedgerEntry.objects.count() == 1


@override_settings(ENERGY_PURCHASE_FIXTURE_ENABLED=True)
def test_atomic_rollback_and_recovery_fence(purchase, monkeypatch):
    from apps.recovery.generation_energy import restore_energy, verify_energy
    from apps.energy.models import EnergyPurchaseReceipt

    manager = EnergyPurchaseReceipt.objects
    original_create = manager.create
    def fail(**kwargs):
        raise ConfigurationError("fixture failure")
    monkeypatch.setattr(manager, "create", fail)
    with pytest.raises(ConfigurationError, match="fixture failure"):
        purchases.record(**purchase)
    assert not LedgerEntry.objects.exists()
    assert CustomerAccount.objects.get(pk=purchase["account_id"]).balance_kwh == 0
    monkeypatch.setattr(manager, "create", original_create)
    purchases.record(**purchase)
    with pytest.raises(ConfigurationError, match="receipt-aware"):
        verify_energy({})
