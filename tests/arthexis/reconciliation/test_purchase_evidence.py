from copy import deepcopy
from uuid import uuid4

import pytest

from apps.configuration.codec import ConfigurationError, digest
from arthexis.reconciliation.generation_purchase import TABLE, validate


def test_receipt_links_and_origin():
    origin, target = str(uuid4()), str(uuid4())
    doc = dict(version=1, currency="MXN", account_id=1, tariff_id=2,
               price_units=50000, energy_units=200000, amount_cents=10000,
               provider="fixture", merchant="merchant", payment_id="payment",
               evidence_digest="a"*64, verification="owner_attested_settlement")
    key = digest({k: doc[k] for k in ("provider", "merchant", "payment_id")})
    item = dict(table=TABLE, id=1, data=dict(
        payment_key=key, command_id=str(uuid4()), account_id=1, ledger_id=3,
        actor_id=1, owner_epoch=1, document=doc, digest=digest(doc),
        created_at="2026-12-13T00:00:00Z", origin_namespace=origin))
    rows = dict(auxiliary={1: item}, account={1: {}}, tariff={2: {}}, ledger={
        3: dict(account_id=1, source="energy.purchase.v1", external_reference=key,
                delta_kwh="20.0000", amount_mxn="100.00")})
    validate(rows, namespace=origin)
    with pytest.raises(ConfigurationError):
        validate(rows, namespace=target)
    for mutation in ("missing", "duplicate", "ledger", "digest"):
        bad = deepcopy(rows)
        if mutation == "missing":
            bad["auxiliary"] = {}
        elif mutation == "duplicate":
            bad["auxiliary"][2] = deepcopy(item)
        elif mutation == "ledger":
            bad["ledger"][3]["amount_mxn"] = "99.99"
        else:
            bad["auxiliary"][1]["data"]["digest"] = "b"*64
        with pytest.raises(ConfigurationError):
            validate(bad, namespace=origin)
