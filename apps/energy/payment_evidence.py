"""Authenticated fixture statements and read-only reversal reconciliation."""
import hashlib
import hmac

from django.conf import settings
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.governance.services import local_operation

from . import purchases
from .models import EnergyPurchaseReceipt

STATUSES = ("pending", "failed", "settled", "partially_reversed", "reversed", "disputed")
IDENTITY_FIELDS = ("provider", "merchant", "payment_id")
BINDING_FIELDS = (*IDENTITY_FIELDS, "account_id", "tariff_id", "price_units", "energy_units", "amount_cents")
AMOUNTS = ("captured_cents", "refunded_cents", "charged_back_cents")
FIELDS = (*IDENTITY_FIELDS, "purchase_binding", "currency", "status", "observed_at", *AMOUNTS)


def purchase_binding(document):
    return digest({key: document[key] for key in BINDING_FIELDS})


def _authenticate(statement, signature):
    if getattr(settings, "ENERGY_PAYMENT_EVIDENCE_FIXTURE_ENABLED", False) is not True:
        raise ConfigurationError("Payment evidence fixture is disabled.")
    if type(statement) is not dict or set(statement) != set(FIELDS):
        raise ConfigurationError("Exact payment statement required.")
    if (any(type(statement[k]) is not str or not purchases.IDENTITY.fullmatch(statement[k])
            for k in IDENTITY_FIELDS)
            or type(signature) is not str or not purchases.HASH.fullmatch(signature)):
        raise ConfigurationError("Invalid payment evidence identity.")
    keys = getattr(settings, "ENERGY_PAYMENT_EVIDENCE_FIXTURE_KEYS", {})
    key = keys.get((statement["provider"], statement["merchant"]))
    if type(key) is not bytes or len(key) < 32:
        raise ConfigurationError("No trusted fixture merchant key.")
    message = ("arthexis.payment-evidence.fixture.v1\n" + canonical_json(statement)).encode()
    expected = hmac.new(key, message, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise ConfigurationError("Payment statement authentication failed.")
    stamp = statement["observed_at"]
    now = int(timezone.now().timestamp())
    if type(stamp) is not int or not now - 300 <= stamp <= now + 30:
        raise ConfigurationError("Payment statement is outside the freshness window.")
    if statement["status"] not in STATUSES or statement["currency"] != "MXN":
        raise ConfigurationError("Unsupported payment statement.")
    if any(type(statement[k]) is not int or not 0 <= statement[k] <= purchases.MAX_UNITS for k in AMOUNTS):
        raise ConfigurationError("Invalid payment statement amount.")


def reconcile(*, actor, receipt_id, statement, signature):
    purchases._positive(receipt_id, 2**53-1)
    with local_operation(actor=actor, operation="energy.payment.reconcile", resource="energy"):
        return verified_receipt(receipt_id, statement, signature)[1]


def verified_receipt(receipt_id, statement, signature):
    """Internal helper; caller must already hold local owner admission."""
    _authenticate(statement, signature)
    row = EnergyPurchaseReceipt.objects.select_related("ledger").filter(pk=receipt_id).first()
    if row is None:
        raise ConfigurationError("Unknown purchase receipt.")
    receipt = purchases._view(row)
    if (any(statement[k] != receipt[k] for k in IDENTITY_FIELDS)
            or statement["purchase_binding"] != purchase_binding(receipt)):
        raise ConfigurationError("Statement does not bind the original purchase.")
    return row, _reconcile(receipt, statement)


def _reconcile(receipt, statement):
    total = receipt["amount_cents"]
    captured, refunded, charged_back = (statement[k] for k in AMOUNTS)
    reversed_cents = refunded + charged_back
    status = statement["status"]
    valid = (
        (status in ("pending", "failed") and captured == reversed_cents == 0)
        or (captured == total and (
            (status == "settled" and reversed_cents == 0)
            or (status == "partially_reversed" and 0 < reversed_cents < captured)
            or (status == "reversed" and reversed_cents == captured)
            or (status == "disputed" and 0 <= reversed_cents < captured)
        ))
    )
    if not valid:
        raise ConfigurationError("Settlement status and monetary amounts conflict.")
    remaining = captured - reversed_cents if status in ("settled", "partially_reversed", "reversed") else None
    # Original sale price, never the current tariff. This is nominal exposure,
    # not a determination of which credits remain unconsumed.
    units, remainder = divmod(reversed_cents * 10**6, receipt["price_units"])
    nominal = units if remaining is not None and not remainder else None
    result = {
        "version": 1, "receipt_id": receipt["receipt_id"], "receipt_digest": receipt["digest"],
        "statement_digest": digest(statement), "status": status, "currency": "MXN",
        "observed_at": statement["observed_at"],
        "captured_cents": captured, "refunded_cents": refunded,
        "charged_back_cents": charged_back, "remaining_settled_cents": remaining,
        "nominal_reversed_energy_units": nominal,
        "requires_reconciliation": status != "settled",
        "fixture_signature_verified": True, "payment_provider_verified": False,
        "credit_mutation_authorized": False, "spending_authorized": False,
    }
    return {**result, "digest": digest(result)}
