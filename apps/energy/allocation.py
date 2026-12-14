"""Advisory FIFO over local fixture evidence, not a settlement authority."""
from decimal import Decimal

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, local_operation

from . import consumption, purchases, reversals
from .models import CustomerAccount, EnergyConsumptionReceipt, EnergyPurchaseReceipt, EnergyReversalReceipt, LedgerEntry

LIMIT = 100
POLICY = "fifo-finalized-reserve-reversals-v1"


def _bounded(query):
    rows = list(query[:LIMIT + 1])
    if len(rows) > LIMIT:
        raise ConfigurationError("Allocation preview exceeds fixture row budget.")
    return rows


def _calculate(lots, sessions):
    # Reserve posted reversals before allocation; actual reversal effective
    # times and session start times are not established by the fixture.
    for lot in lots:
        lot["allocated_units"] = 0
        reserve = lot["reserved_reversal_units"]
        if reserve is not None and not 0 <= reserve <= lot["issued_units"]:
            raise GovernanceConflict("Reversed quantity exceeds original purchase.")
        lot["blocked_units"] = lot["issued_units"] if reserve is None else 0
        lot["remaining_units"] = lot["issued_units"] - reserve if reserve is not None else 0
    allocations = []
    for session in sessions:
        needed = session["energy_units"]
        lines = []
        for lot in lots:
            if lot["issued_at"] >= session["ended_at"] or needed == 0:
                continue
            amount = min(needed, lot["remaining_units"])
            if amount:
                lot["allocated_units"] += amount
                lot["remaining_units"] -= amount
                needed -= amount
                lines.append({"purchase_id": lot["purchase_id"], "energy_units": amount})
        allocations.append({**session, "allocations": lines, "unallocated_units": needed})
    return allocations


def preview(*, actor, account_id):
    purchases._positive(account_id, 2**53-1)
    with local_operation(actor=actor, operation="energy.allocation.preview", resource="energy"):
        account = CustomerAccount.objects.filter(pk=account_id, active=True).first()
        if account is None:
            raise ConfigurationError("Active commercial account required.")
        return _preview(account)


def _preview(account):
    from apps.recovery.models import HistoricalReference

    if HistoricalReference.objects.filter(kind="auxiliary",
            document__table="energy_energyconsumptionreceipt", document__data__account_id=account.pk).exists():
        raise GovernanceConflict("Archived consumption requires reconciliation before allocation.")
    records = _bounded(EnergyPurchaseReceipt.objects.filter(account=account)
                       .select_related("ledger").order_by("created_at", "pk"))
    sessions = _bounded(EnergyConsumptionReceipt.objects.filter(account=account).order_by("pk"))
    ledger = _bounded(LedgerEntry.objects.filter(account=account).order_by("pk"))
    _bounded(EnergyReversalReceipt.objects.filter(purchase__account=account).order_by("pk"))
    lots, events, expected_ledger = [], [], set()
    for row in records:
        doc = purchases._view(row)
        history = reversals._history(row)
        expected_ledger.add(row.ledger_id)
        expected_ledger.update(item.ledger_id for item in history)
        last = history[-1].document if history else None
        lots.append(dict(purchase_id=row.pk, purchase_digest=row.digest,
                         issued_at=int(row.created_at.timestamp()), issued_units=doc["energy_units"],
                         original_price_units=doc["price_units"],
                         reserved_reversal_units=last["nominal_reversed_energy_units"] if last else 0,
                         reversal_digests=[item.digest for item in history],
                         net_posted_cents=last["remaining_settled_cents"] if last else doc["amount_cents"]))
    if expected_ledger != {row.pk for row in ledger} or sum((row.delta_kwh for row in ledger), Decimal(0)) != account.balance_kwh:
        raise GovernanceConflict("Account contains unclassified movements or inconsistent balance.")
    for row in sessions:
        doc = consumption._view(row)
        if doc["attribution"]["account_key"] != account.key:
            raise GovernanceConflict("Consumption account identity changed.")
        events.append(dict(receipt_id=row.pk, receipt_digest=row.digest,
                           ended_at=doc["report"]["ended_at"], energy_units=doc["report"]["energy_units"]))
    events.sort(key=lambda event: (event["ended_at"], event["receipt_id"]))
    allocations = _calculate(lots, events)
    # Face value is not delivery cost, refund eligibility or available cash.
    # Keep exact price*quantity numerator, in millionths of MXN cents.
    face_value = sum(lot["remaining_units"] * lot["original_price_units"] for lot in lots)
    result = {
        "version": 1, "policy": POLICY, "account_id": account.pk,
        "lots": lots, "sessions": allocations,
        "issued_units": sum(lot["issued_units"] for lot in lots),
        "allocated_units": sum(lot["allocated_units"] for lot in lots),
        "remaining_units": sum(lot["remaining_units"] for lot in lots),
        "blocked_units": sum(lot["blocked_units"] for lot in lots),
        "reserved_reversal_units": sum(lot["reserved_reversal_units"] or 0 for lot in lots),
        "unallocated_units": sum(event["unallocated_units"] for event in allocations),
        "net_posted_cents": sum(lot["net_posted_cents"] for lot in lots),
        "remaining_face_value_cents_ceiling": (face_value + 999999) // 1000000,
        "delivery_reserve_cents": None, "spendable_cash_cents": None,
        "coverage_verified": False, "credit_mutation_authorized": False, "spending_authorized": False,
    }
    return {**result, "digest": digest(result)}
