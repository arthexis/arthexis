import hashlib
import hmac
import json

import pytest
from django.core.exceptions import PermissionDenied
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.energy import payment_evidence as evidence, purchases
from apps.energy.models import CustomerAccount, EnergyPurchaseReceipt, LedgerEntry
from apps.governance.models import OwnerState
from apps.integrations.product_fixture import EnergyFixtureProvider
from apps.integrations.provider import FixturePrincipal
from tests.apps.energy.test_purchases import purchase
from tests.apps.integrations.test_context import _initialize, _rpc

pytestmark = pytest.mark.django_db
KEY = b"fixture-only-key-" * 3


def signed(statement, key=KEY):
    message = ("arthexis.payment-evidence.fixture.v1\n" + canonical_json(statement)).encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


@pytest.fixture
def payment(purchase, settings):
    settings.ENERGY_PURCHASE_FIXTURE_ENABLED = True
    receipt = purchases.record(**purchase)
    statement = dict(provider=receipt["provider"], merchant=receipt["merchant"],
                     payment_id=receipt["payment_id"], purchase_binding=evidence.purchase_binding(receipt),
                     currency="MXN", status="settled", observed_at=int(timezone.now().timestamp()),
                     captured_cents=10000, refunded_cents=0, charged_back_cents=0)
    return purchase["actor"], receipt, statement


@override_settings(ENERGY_PURCHASE_FIXTURE_ENABLED=True,
                   ENERGY_PAYMENT_EVIDENCE_FIXTURE_ENABLED=True,
                   ENERGY_PAYMENT_EVIDENCE_FIXTURE_KEYS={("fixture", "merchant-1"): KEY})
def test_authenticated_settlement_and_reversal(payment):
    actor, receipt, statement = payment
    def reconcile(**changes):
        value = {**statement, **changes}
        return evidence.reconcile(actor=actor, receipt_id=receipt["receipt_id"],
                                  statement=value, signature=signed(value))
    result = reconcile()
    assert result["fixture_signature_verified"] and not result["payment_provider_verified"]
    assert result["remaining_settled_cents"] == 10000
    assert result["digest"] == digest({k: v for k, v in result.items() if k != "digest"})
    partial = reconcile(status="partially_reversed", refunded_cents=2000, charged_back_cents=1000)
    assert partial["remaining_settled_cents"] == 7000
    assert partial["nominal_reversed_energy_units"] == 60000
    assert partial["requires_reconciliation"] and not partial["credit_mutation_authorized"]
    assert reconcile(status="reversed", refunded_cents=10000)["remaining_settled_cents"] == 0
    assert reconcile(status="disputed")["remaining_settled_cents"] is None
    assert reconcile(status="pending", captured_cents=0)["remaining_settled_cents"] is None
    assert reconcile(status="failed", captured_cents=0)["nominal_reversed_energy_units"] is None
    for changes in (dict(status="settled", refunded_cents=1),
                    dict(status="reversed", refunded_cents=9000),
                    dict(status="partially_reversed", refunded_cents=9000, charged_back_cents=2000),
                    dict(purchase_binding="0"*64),
                    dict(observed_at=statement["observed_at"]-360),
                    dict(observed_at=statement["observed_at"]+60),
                    dict(merchant="other")):
        with pytest.raises(ConfigurationError):
            reconcile(**changes)
    assert CustomerAccount.objects.get().balance_kwh == 20
    assert LedgerEntry.objects.count() == EnergyPurchaseReceipt.objects.count() == 1


@override_settings(ENERGY_PURCHASE_FIXTURE_ENABLED=True)
def test_payment_evidence_disabled(payment):
    actor, receipt, statement = payment
    with pytest.raises(ConfigurationError, match="disabled"):
        evidence.reconcile(actor=actor, receipt_id=receipt["receipt_id"],
                           statement=statement, signature=signed(statement))


@override_settings(ENERGY_PURCHASE_FIXTURE_ENABLED=True,
                   ENERGY_PAYMENT_EVIDENCE_FIXTURE_ENABLED=True,
                   ENERGY_PAYMENT_EVIDENCE_FIXTURE_KEYS={("fixture", "merchant-1"): KEY})
def test_signature_owner_and_adapter_parity(payment, django_user_model):
    actor, receipt, statement = payment
    args = dict(receipt_id=receipt["receipt_id"], statement=statement, signature=signed(statement))
    for altered in ({**args, "signature": signed(statement, b"wrong-key")},
                    {**args, "statement": {**statement, "captured_cents": 9999}}):
        with pytest.raises(ConfigurationError, match="authentication failed"):
            evidence.reconcile(actor=actor, **altered)
    other = django_user_model.objects.create_superuser(username="not-owner")
    with pytest.raises(PermissionDenied):
        evidence.reconcile(actor=other, **args)
    result = evidence.reconcile(actor=actor, **args)
    state = OwnerState.objects.get(pk=1)
    fixture = EnergyFixtureProvider(FixturePrincipal(actor.pk, state.epoch, state.context_namespace))
    _initialize(fixture)
    operation = "arthexis_energy_payment_reconcile"
    reply = _rpc(fixture, "tools/call", {"name": operation, "arguments": args})
    assert reply["result"]["structuredContent"] == result
    client = Client()
    client.force_login(actor)
    response = client.post(reverse("admin:energy_energypurchasereceipt_operations"),
                           {"operation": operation, "arguments": json.dumps(args)})
    assert response.status_code == 200
    assert json.loads(response.context["result"]) == result
    assert LedgerEntry.objects.count() == 1


def test_fractional_reversal_is_not_rounded():
    receipt = {"receipt_id": 1, "digest": "a"*64, "amount_cents": 100,
               "price_units": 30000}
    statement = {"status": "partially_reversed", "captured_cents": 100,
                 "refunded_cents": 1, "charged_back_cents": 0, "observed_at": 1}
    result = evidence._reconcile(receipt, statement)
    assert result["nominal_reversed_energy_units"] is None
    assert result["remaining_settled_cents"] == 99
