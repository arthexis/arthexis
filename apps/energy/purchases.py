"""Owner-attested settlement import; never contacts a payment provider."""
import re
from decimal import Decimal
from uuid import UUID

from django.conf import settings

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, local_operation

from .models import CustomerAccount, EnergyPurchaseReceipt, LedgerEntry

SOURCE = "energy.purchase.v1"
MAX_UNITS = 10**12 - 1
MAX_PRICE = 10**10 - 1
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,119}")
HASH = re.compile(r"[0-9a-f]{64}")


def _positive(value, maximum):
    if type(value) is not int or not 1 <= value <= maximum:
        raise ConfigurationError("Positive bounded integer required.")


def _view(row):
    doc = row.document
    key = digest({k: doc[k] for k in ("provider", "merchant", "payment_id")})
    ledger = row.ledger
    if (digest(doc) != row.digest or row.payment_key != key
            or doc["account_id"] != row.account_id or ledger.account_id != row.account_id
            or ledger.source != SOURCE or ledger.external_reference != key
            or ledger.delta_kwh != Decimal(doc["energy_units"]).scaleb(-4)
            or ledger.amount_mxn != Decimal(doc["amount_cents"]).scaleb(-2)):
        raise GovernanceConflict("Purchase receipt or ledger integrity differs.")
    return {"receipt_id": row.pk, "ledger_id": ledger.pk, "digest": row.digest,
            "owner_epoch": row.owner_epoch, "payment_provider_verified": False, **doc}


def record(*, actor, account_id, tariff_id, price_units, energy_units, amount_cents,
           provider, merchant, payment_id, evidence_digest, command_id):
    for value, maximum in ((account_id, 2**53-1), (tariff_id, 2**53-1),
                           (price_units, MAX_PRICE), (energy_units, MAX_UNITS),
                           (amount_cents, MAX_UNITS)):
        _positive(value, maximum)
    if (type(command_id) is not UUID or type(evidence_digest) is not str
            or not HASH.fullmatch(evidence_digest)
            or any(type(v) is not str or not IDENTITY.fullmatch(v)
                   for v in (provider, merchant, payment_id))):
        raise ConfigurationError("Exact settled payment identity and evidence digest required.")
    if price_units * energy_units != amount_cents * 10**6:
        raise ConfigurationError("Payment must exactly match quoted energy at tariff; no rounding.")
    doc = {"version": 1, "currency": "MXN", "account_id": account_id, "tariff_id": tariff_id,
           "price_units": price_units, "energy_units": energy_units, "amount_cents": amount_cents,
           "provider": provider, "merchant": merchant, "payment_id": payment_id,
           "evidence_digest": evidence_digest, "verification": "owner_attested_settlement"}
    key = digest({k: doc[k] for k in ("provider", "merchant", "payment_id")})
    fingerprint = digest(doc)
    # The preview implementation must not issue live commercial credit until
    # provider verification, refunds and recovery are accepted.
    if getattr(settings, "ENERGY_PURCHASE_FIXTURE_ENABLED", False) is not True:
        raise ConfigurationError("Purchase fixture is disabled.")
    with local_operation(actor=actor, operation="energy.purchase.record", resource="energy") as auth:
        prior = EnergyPurchaseReceipt.objects.filter(command_id=command_id).first()
        if prior:
            if (prior.digest != fingerprint or prior.actor_id != auth.actor_id
                    or prior.owner_epoch != auth.owner_epoch):
                raise GovernanceConflict("Purchase command conflicts.")
            return _view(prior)
        if (EnergyPurchaseReceipt.objects.filter(payment_key=key).exists()
                or LedgerEntry.objects.filter(source=SOURCE, external_reference=key).exists()):
            raise GovernanceConflict("Payment already recorded; reconcile original receipt.")
        account = CustomerAccount.objects.select_related("tariff").filter(pk=account_id).first()
        if (account is None or not account.active or account.tariff_id != tariff_id
                or not account.tariff.active or account.tariff.price_mxn_per_kwh != Decimal(price_units).scaleb(-4)):
            raise GovernanceConflict("Account or tariff changed.")
        quantity = Decimal(energy_units).scaleb(-4)
        new_balance = account.balance_kwh + quantity
        if not 0 <= new_balance <= Decimal(MAX_UNITS).scaleb(-4):
            raise GovernanceConflict("Energy balance exceeds bounds.")
        ledger = LedgerEntry.objects.create(account=account, delta_kwh=quantity,
                    amount_mxn=Decimal(amount_cents).scaleb(-2), source=SOURCE, external_reference=key)
        account.balance_kwh = new_balance
        account.save(update_fields=["balance_kwh"])
        row = EnergyPurchaseReceipt.objects.create(payment_key=key, command_id=command_id,
                    account=account, ledger=ledger, actor_id=auth.actor_id,
                    owner_epoch=auth.owner_epoch, document=doc, digest=fingerprint)
        return _view(row)

def inspect(*, actor, receipt_id):
    _positive(receipt_id, 2**53-1)
    with local_operation(actor=actor, operation="energy.purchase.inspect", resource="energy"):
        row = EnergyPurchaseReceipt.objects.select_related("ledger").filter(pk=receipt_id).first()
        if row is None:
            raise ConfigurationError("Unknown purchase receipt.")
        return _view(row)
