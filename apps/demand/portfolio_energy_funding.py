"""Connect declared supply costs to portfolio cash-coverage scenarios."""
from apps.configuration.codec import ConfigurationError, digest
from apps.energy import allocation, purchases
from apps.energy.models import CustomerAccount
from apps.governance.services import local_operation

from . import portfolio, portfolio_sustainability as funding

CASH_FIELDS = tuple(key for key in funding.CASH_FIELDS if key != "energy_delivery_reserve")
COST_FIELDS = ("account_id", "cost_reference", "supply_price_units", "unpaid_supply_cents")


def _costs(account_costs):
    if type(account_costs) is not list or len(account_costs) > allocation.LIMIT:
        raise ConfigurationError("Bounded account cost list required.")
    costs = {}
    for line in account_costs:
        if type(line) is not dict or set(line) != set(COST_FIELDS):
            raise ConfigurationError("Exact account cost fields required.")
        account_id = line["account_id"]
        purchases._positive(account_id, 2**53-1)
        if (account_id in costs or type(line["cost_reference"]) is not str
                or not funding.REF.fullmatch(line["cost_reference"])):
            raise ConfigurationError("Unique account and bounded cost reference required.")
        price = line["supply_price_units"]
        if price is not None and (type(price) is not int or not 0 <= price <= purchases.MAX_PRICE):
            raise ConfigurationError("Use integer supply price units or null.")
        funding._amount(line["unpaid_supply_cents"])
        costs[account_id] = line
    return costs


def _reserve(account, cost):
    scenario = allocation._preview(account)
    # Posted reversals have not cancelled energy credits. Blocked and
    # reversal-reserved units therefore remain delivery exposure.
    units = scenario["issued_units"] - scenario["allocated_units"]
    price, unpaid = cost["supply_price_units"], cost["unpaid_supply_cents"]
    future = (units * price + 999999) // 1000000 if price is not None else None
    funding._amount(future)
    reserve = future + unpaid if future is not None and unpaid is not None else None
    funding._amount(reserve)
    return {**cost, "allocation_digest": scenario["digest"],
            "delivery_exposure_units": units, "unallocated_units": scenario["unallocated_units"],
            "future_supply_cents": future, "total_supply_reserve_cents": reserve}


def preview(*, actor, snapshot_id, account_costs, cash, infrastructure):
    if type(cash) is not dict or set(cash) != set(CASH_FIELDS):
        raise ConfigurationError("Cash scenario must exclude the derived energy reserve.")
    costs = _costs(account_costs)
    with local_operation(actor=actor, operation="portfolio.energy_funding.preview", resource="portfolio"):
        snapshot, _, _ = portfolio._load(snapshot_id)
        accounts = allocation._bounded(CustomerAccount.objects.order_by("pk"))
        if set(costs) != {account.pk for account in accounts}:
            raise ConfigurationError("Cost coverage must include every local commercial account.")
        lines = [_reserve(account, costs[account.pk]) for account in accounts]
        total = (sum(line["total_supply_reserve_cents"] for line in lines)
                 if all(line["total_supply_reserve_cents"] is not None for line in lines) else None)
        result = {"version": 1, "currency": "MXN", "snapshot_id": snapshot.pk,
                  "snapshot_digest": snapshot.digest, "account_costs": lines,
                  "evidence_verified": False, "spending_authorized": False,
                  **funding.evaluate(cash={**cash, "energy_delivery_reserve": total},
                                     infrastructure=infrastructure)}
        return {**result, "digest": digest(result)}
