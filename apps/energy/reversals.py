"""Record posted fixture reversals without inventing credit allocation."""
from decimal import Decimal
from uuid import UUID

from django.conf import settings

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, local_operation

from . import payment_evidence, purchases
from .models import EnergyReversalReceipt, LedgerEntry

SOURCE = "energy.reversal.v1"
LIMIT = 1000


def _document(purchase, statement, result, previous):
    old = previous.document["statement"] if previous else {}
    refund = statement["refunded_cents"] - old.get("refunded_cents", 0)
    chargeback = statement["charged_back_cents"] - old.get("charged_back_cents", 0)
    if (refund < 0 or chargeback < 0 or refund + chargeback <= 0
            or (previous and statement["observed_at"] <= old["observed_at"])):
        raise GovernanceConflict("Reversal must advance posted cumulative amounts and time.")
    return {
        "version": 1, "purchase_id": purchase.pk, "purchase_digest": purchase.digest,
        "previous_id": previous.pk if previous else None,
        "previous_digest": previous.digest if previous else None,
        "statement": dict(statement), "statement_digest": result["statement_digest"],
        "refund_delta_cents": refund, "chargeback_delta_cents": chargeback,
        "remaining_settled_cents": result["remaining_settled_cents"],
        "nominal_reversed_energy_units": result["nominal_reversed_energy_units"],
        "allocation_status": "unresolved", "payment_provider_verified": False,
    }


def _view(row):
    doc = row.document
    ledger = row.ledger
    if (digest(doc) != row.digest or doc["purchase_id"] != row.purchase_id
            or doc["purchase_digest"] != row.purchase.digest or doc["previous_id"] != row.previous_id
            or digest(doc["statement"]) != doc["statement_digest"]
            or ledger.account_id != row.purchase.account_id or ledger.source != SOURCE
            or ledger.external_reference != row.digest or ledger.delta_kwh != 0
            or ledger.amount_mxn != -Decimal(doc["refund_delta_cents"] + doc["chargeback_delta_cents"]).scaleb(-2)):
        raise GovernanceConflict("Reversal receipt or compensating ledger differs.")
    purchases._view(row.purchase)
    return {"receipt_id": row.pk, "ledger_id": row.ledger_id, "digest": row.digest,
            "owner_epoch": row.owner_epoch, **doc}


def _history(purchase):
    rows = list(EnergyReversalReceipt.objects.filter(purchase=purchase)
                .select_related("ledger", "purchase__ledger").order_by("pk")[:LIMIT+1])
    if len(rows) > LIMIT:
        raise GovernanceConflict("Reversal history exceeds fixture limit.")
    previous = None
    for row in rows:
        _view(row)
        statement = row.document["statement"]
        result = payment_evidence._reconcile(purchases._view(purchase), statement)
        if (result["status"] not in ("partially_reversed", "reversed")
                or any(statement[k] != purchase.document[k] for k in payment_evidence.IDENTITY_FIELDS)
                or statement["purchase_binding"] != payment_evidence.purchase_binding(purchase.document)
                or row.document != _document(purchase, statement, result, previous)):
            raise GovernanceConflict("Reversal history differs.")
        previous = row
    return rows


def record(*, actor, purchase_id, expected_previous_id, statement, signature, command_id):
    purchases._positive(purchase_id, 2**53-1)
    if expected_previous_id is not None:
        purchases._positive(expected_previous_id, 2**53-1)
    if type(command_id) is not UUID:
        raise ConfigurationError("Exact reversal command UUID required.")
    if getattr(settings, "ENERGY_PURCHASE_FIXTURE_ENABLED", False) is not True:
        raise ConfigurationError("Purchase fixture is disabled.")
    with local_operation(actor=actor, operation="energy.reversal.record", resource="energy") as auth:
        purchase, result = payment_evidence.verified_receipt(purchase_id, statement, signature)
        if result["status"] not in ("partially_reversed", "reversed"):
            raise ConfigurationError("Only posted reversal states can be recorded.")
        history = _history(purchase)
        prior = EnergyReversalReceipt.objects.filter(command_id=command_id).first()
        if prior:
            if (prior.purchase_id != purchase_id or prior.actor_id != auth.actor_id
                    or prior.owner_epoch != auth.owner_epoch or prior.previous_id != expected_previous_id
                    or prior.document["statement"] != statement):
                raise GovernanceConflict("Reversal command conflicts.")
            return _view(prior)
        previous = history[-1] if history else None
        if len(history) >= LIMIT or expected_previous_id != (previous.pk if previous else None):
            raise GovernanceConflict("Reversal history changed; reconcile latest receipt.")
        document = _document(purchase, statement, result, previous)
        fingerprint = digest(document)
        if LedgerEntry.objects.filter(source=SOURCE, external_reference=fingerprint).exists():
            raise GovernanceConflict("Reversal ledger already recorded.")
        ledger = LedgerEntry.objects.create(
            account_id=purchase.account_id, delta_kwh=Decimal(0),
            amount_mxn=-Decimal(document["refund_delta_cents"] + document["chargeback_delta_cents"]).scaleb(-2),
            source=SOURCE, external_reference=fingerprint)
        row = EnergyReversalReceipt.objects.create(
            purchase=purchase, previous=previous, ledger=ledger, command_id=command_id,
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch, document=document, digest=fingerprint)
        return _view(row)


def inspect(*, actor, receipt_id):
    purchases._positive(receipt_id, 2**53-1)
    with local_operation(actor=actor, operation="energy.reversal.inspect", resource="energy"):
        row = EnergyReversalReceipt.objects.select_related("purchase__ledger", "ledger").filter(pk=receipt_id).first()
        if row is None:
            raise ConfigurationError("Unknown reversal receipt.")
        _history(row.purchase)
        return _view(row)
