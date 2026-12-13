"""Advisory cash coverage, not accounting evidence or spending authority."""

import re

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import local_operation

from . import portfolio

MAX_CENTS = 10**10
CASH_FIELDS = ("settled_unspent_cash", "energy_delivery_reserve", "refund_reserve",
               "other_obligations", "prior_commitments")
CATEGORIES = ("hosting", "compute", "inference", "storage", "connectivity", "other")
REF = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,119}")


def _amount(value):
    if value is not None and (type(value) is not int or not 0 <= value <= MAX_CENTS):
        raise ConfigurationError("Use nonnegative integer MXN cents or null.")


def evaluate(*, cash, infrastructure):
    if type(cash) is not dict or set(cash) != set(CASH_FIELDS):
        raise ConfigurationError("Exact cash scenario fields required.")
    if type(infrastructure) is not list or not 1 <= len(infrastructure) <= 100:
        raise ConfigurationError("One to 100 infrastructure cost lines required.")
    for value in cash.values():
        _amount(value)
    seen = set()
    for line in infrastructure:
        if (type(line) is not dict or set(line) != {"reference", "category", "unpaid_cents"}
                or type(line["reference"]) is not str or not REF.fullmatch(line["reference"])
                or line["category"] not in CATEGORIES or line["reference"] in seen):
            raise ConfigurationError("Unique bounded infrastructure cost references required.")
        seen.add(line["reference"])
        _amount(line["unpaid_cents"])
    lines = sorted(infrastructure, key=lambda line: line["reference"])
    missing = [key for key in CASH_FIELDS if cash[key] is None]
    missing += ["infrastructure:" + line["reference"] for line in lines if line["unpaid_cents"] is None]
    result = dict(available_cents=None, reserve_shortfall_cents=None, infrastructure_due_cents=None,
                  funding_ceiling_cents=None, funding_gap_cents=None, coverage_bp=None)
    if not missing:
        remainder = cash["settled_unspent_cash"] - sum(cash[key] for key in CASH_FIELDS[1:])
        available = max(0, remainder)
        due = sum(line["unpaid_cents"] for line in lines)
        result.update(available_cents=available, reserve_shortfall_cents=max(0, -remainder),
                      infrastructure_due_cents=due, funding_ceiling_cents=min(available, due),
                      funding_gap_cents=max(0, due - available),
                      coverage_bp=available * 10000 // due if due else None)
    return {**result, "missing": missing, "cash": dict(cash), "infrastructure": lines}


def preview(*, actor, snapshot_id, cash, infrastructure):
    with local_operation(actor=actor, operation="portfolio.sustainability.preview", resource="portfolio"):
        snapshot, _, _ = portfolio._load(snapshot_id)
        result = {"version": 1, "currency": "MXN", "snapshot_id": snapshot.pk,
                  "snapshot_digest": snapshot.digest, "evidence_verified": False,
                  "spending_authorized": False, **evaluate(cash=cash, infrastructure=infrastructure)}
        return {**result, "digest": digest(result)}
