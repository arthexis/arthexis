from decimal import Decimal
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.test import override_settings

from apps.configuration.codec import ConfigurationError
from apps.energy import reversals
from apps.energy.models import CustomerAccount, EnergyReversalReceipt, LedgerEntry
from apps.governance.services import GovernanceConflict
from tests.apps.energy.test_purchases import purchase
from tests.apps.energy.test_payment_evidence import KEY, payment, signed

pytestmark = [pytest.mark.django_db,
              pytest.mark.usefixtures("payment")]


@pytest.fixture
def posted(payment, settings):
    settings.ENERGY_PURCHASE_FIXTURE_ENABLED = True
    settings.ENERGY_PAYMENT_EVIDENCE_FIXTURE_ENABLED = True
    settings.ENERGY_PAYMENT_EVIDENCE_FIXTURE_KEYS = {("fixture", "merchant-1"): KEY}
    actor, receipt, statement = payment
    statement.update(status="partially_reversed", refunded_cents=2000)
    return dict(actor=actor, purchase_id=receipt["receipt_id"], expected_previous_id=None,
                statement=statement, signature=signed(statement), command_id=uuid4())


def revised(args, **changes):
    statement = {**args["statement"], **changes}
    return {**args, "statement": statement, "signature": signed(statement)}


def test_compensation_and_replay(posted):
    first = reversals.record(**posted)
    assert first["refund_delta_cents"] == 2000
    assert first["chargeback_delta_cents"] == 0
    assert first["allocation_status"] == "unresolved"
    assert reversals.record(**posted) == first
    with pytest.raises(GovernanceConflict):
        reversals.record(**{**posted, "command_id": uuid4()})
    second_args = revised(posted, status="reversed", charged_back_cents=8000,
                          observed_at=posted["statement"]["observed_at"]+1)
    second_args.update(command_id=uuid4(), expected_previous_id=first["receipt_id"])
    second = reversals.record(**second_args)
    assert second["refund_delta_cents"] == 0
    assert second["chargeback_delta_cents"] == 8000
    assert second["remaining_settled_cents"] == 0
    assert second["previous_digest"] == first["digest"]
    assert reversals.record(**posted) == first
    assert reversals.inspect(actor=posted["actor"], receipt_id=second["receipt_id"]) == second
    assert CustomerAccount.objects.get().balance_kwh == Decimal("20")
    assert list(LedgerEntry.objects.filter(source=reversals.SOURCE).order_by("pk")
                .values_list("delta_kwh", "amount_mxn")) == [(Decimal(0), Decimal(-20)), (Decimal(0), Decimal(-80))]
    assert EnergyReversalReceipt.objects.count() == 2


def test_reject_stale_disputed_and_tampered(posted, django_user_model):
    first = reversals.record(**posted)
    args = {**posted, "command_id": uuid4(), "expected_previous_id": first["receipt_id"]}
    for statement in (
        revised(args, refunded_cents=1000),
        revised(args, refunded_cents=3000),
        revised(args, status="disputed", refunded_cents=3000),
    ):
        with pytest.raises((ConfigurationError, GovernanceConflict)):
            reversals.record(**statement)
    other = django_user_model.objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        reversals.record(**{**args, "actor": other})
    LedgerEntry.objects.filter(pk=first["ledger_id"]).update(amount_mxn=Decimal("-19.99"))
    with pytest.raises(GovernanceConflict):
        reversals.inspect(actor=posted["actor"], receipt_id=first["receipt_id"])
    assert EnergyReversalReceipt.objects.count() == 1


def test_approval_and_adapter_parity(posted):
    import json
    from django.test import Client
    from django.urls import reverse
    from apps.governance.models import OwnerState
    from apps.integrations.product_fixture import EnergyFixtureProvider
    from apps.integrations.provider import FixturePrincipal
    from tests.apps.integrations.test_context import _initialize, _rpc

    actor = posted["actor"]
    state = OwnerState.objects.get(pk=1)
    fixture = EnergyFixtureProvider(FixturePrincipal(actor.pk, state.epoch, state.context_namespace))
    _initialize(fixture)
    args = {k: v for k, v in posted.items() if k != "actor"}
    args["command_id"] = str(args["command_id"])
    name = "arthexis_energy_reversal_record"
    def rpc(name, arguments):
        return _rpc(fixture, "tools/call", {"name": name, "arguments": arguments})
    assert rpc(name, args)["error"]["code"] == -32001
    client = Client()
    client.force_login(actor)
    url = reverse("admin:energy_energypurchasereceipt_operations")
    data = {"operation": name, "arguments": json.dumps(args)}
    preview = client.post(url, data)
    assert preview.status_code == 200
    confirmed = client.post(url, {**data, "confirm": "on", "approve_only": "on",
                                   "approval_digest": preview.context["form"].initial["approval_digest"]})
    assert confirmed.status_code == 200
    approval_id = json.loads(confirmed.context["result"])["approval_id"]
    assert not EnergyReversalReceipt.objects.exists()
    result = rpc(name, {**args, "approval_id": approval_id})["result"]["structuredContent"]
    read = "arthexis_energy_reversal_inspect"
    read_args = {"receipt_id": result["receipt_id"]}
    assert rpc(read, read_args)["result"]["structuredContent"] == result
    manual = client.post(url, {"operation": read, "arguments": json.dumps(read_args)})
    assert json.loads(manual.context["result"]) == result


def test_rollback_and_recovery_fence(posted, monkeypatch):
    from apps.recovery.generation_energy import verify_energy
    from arthexis.reconciliation.generation_purchase import validate
    manager = EnergyReversalReceipt.objects
    original = manager.create
    def fail(**kwargs):
        raise ConfigurationError("fixture failure")
    monkeypatch.setattr(manager, "create", fail)
    with pytest.raises(ConfigurationError, match="fixture failure"):
        reversals.record(**posted)
    assert LedgerEntry.objects.count() == 1
    monkeypatch.setattr(manager, "create", original)
    reversals.record(**posted)
    with pytest.raises(ConfigurationError, match="reversal-aware"):
        verify_energy({})
    with pytest.raises(ConfigurationError, match="Reversal receipt and ledger"):
        validate({"ledger": {1: {"source": reversals.SOURCE}}})


def test_disabled(posted):
    with override_settings(ENERGY_PURCHASE_FIXTURE_ENABLED=False):
        with pytest.raises(ConfigurationError, match="disabled"):
            reversals.record(**posted)
    assert LedgerEntry.objects.count() == 1


def test_archived_compensation_chain(posted):
    from copy import deepcopy
    from apps.governance.models import OwnerState
    from apps.energy.models import EnergyPurchaseReceipt
    from arthexis.reconciliation.generation_purchase import TABLE as PURCHASE_TABLE, validate
    from arthexis.reconciliation.generation_reversal import TABLE as REVERSAL_TABLE

    first = reversals.record(**posted)
    args = revised(posted, status="reversed", charged_back_cents=8000,
                   observed_at=posted["statement"]["observed_at"]+1)
    args.update(command_id=uuid4(), expected_previous_id=first["receipt_id"])
    reversals.record(**args)
    origin = str(OwnerState.objects.get().context_namespace)
    purchase = EnergyPurchaseReceipt.objects.get()
    rows = {"account": {purchase.account_id: {}},
            "tariff": {purchase.document["tariff_id"]: {}}, "ledger": {}, "auxiliary": {}}
    for ledger in LedgerEntry.objects.all():
        rows["ledger"][ledger.pk] = dict(account_id=ledger.account_id, source=ledger.source,
            external_reference=ledger.external_reference, delta_kwh=format(ledger.delta_kwh, ".4f"),
            amount_mxn=format(ledger.amount_mxn, ".2f"))
    def evidence(row, table, **links):
        data = dict(ledger_id=row.ledger_id, actor_id=row.actor_id, owner_epoch=row.owner_epoch,
                    command_id=str(row.command_id), document=row.document, digest=row.digest,
                    created_at=row.created_at.isoformat(), origin_namespace=origin, **links)
        return dict(table=table, id=row.pk, data=data)
    rows["auxiliary"][1] = evidence(purchase, PURCHASE_TABLE, payment_key=purchase.payment_key,
                                     account_id=purchase.account_id)
    for i, row in enumerate(EnergyReversalReceipt.objects.order_by("pk"), start=2):
        rows["auxiliary"][i] = evidence(row, REVERSAL_TABLE, purchase_id=row.purchase_id,
                                         previous_id=row.previous_id)
    validate(rows, namespace=origin)
    for mode in ("missing", "duplicate", "wrong_previous", "wrong_ledger", "foreign_origin"):
        bad = deepcopy(rows)
        if mode == "missing":
            del bad["auxiliary"][2]
        elif mode == "duplicate":
            bad["auxiliary"][4] = deepcopy(bad["auxiliary"][3])
        elif mode == "wrong_previous":
            bad["auxiliary"][3]["data"]["previous_id"] = None
        elif mode == "wrong_ledger":
            ledger_id = bad["auxiliary"][3]["data"]["ledger_id"]
            bad["ledger"][ledger_id]["amount_mxn"] = "-79.00"
        else:
            bad["auxiliary"][3]["data"]["origin_namespace"] = str(uuid4())
        with pytest.raises(ConfigurationError):
            validate(bad, namespace=origin)
