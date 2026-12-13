"""Inert purchase evidence; never restores actor authority or issues credits."""
from decimal import Decimal
from uuid import UUID

from apps.configuration.codec import ConfigurationError, digest, loads
from apps.energy.purchases import HASH, IDENTITY, MAX_PRICE, MAX_UNITS, SOURCE
from apps.workflows.definitions import positive

from .generation import _shape, _uuid
from .generation_ocpp import _time

TABLE = "energy_energypurchasereceipt"
FIELDS = "id payment_key command_id account_id ledger_id actor_id owner_epoch document digest created_at"
DOCUMENT_FIELDS = ("version currency account_id tariff_id price_units energy_units amount_cents "
                   "provider merchant payment_id evidence_digest verification")


def _check(condition):
    if not condition:
        raise ConfigurationError("Purchase receipt and ledger evidence differ.")


def entries(rows):
    return [item for item in rows.get("auxiliary", {}).values()
            if isinstance(item, dict) and item.get("table") == TABLE]


def extract(extractor, time, namespace):
    present = TABLE in extractor.tables
    applied = extractor.connection.execute(
        "SELECT 1 FROM django_migrations WHERE app='energy' AND name='0005_purchase_receipt'"
    ).fetchone() is not None
    _check(present == applied)
    if present:
        for row in extractor.select(TABLE, FIELDS):
            pk = row.pop("id")
            row["command_id"] = str(UUID(row["command_id"]))
            row["document"] = loads(row["document"])
            row["created_at"] = time(row["created_at"])
            row["origin_namespace"] = namespace
            extractor.put("auxiliary", len(extractor.rows["auxiliary"]) + 1,
                          {"table": TABLE, "id": pk, "data": row})
    # An imported receipt is archival only. Carry the original source
    # identity and document forward, not a new local receipt or actor.
    for reference in extractor.rows["prior_reference"].values():
        if reference["kind"] == "auxiliary":
            item = loads(reference["document"])
            if isinstance(item, dict) and item.get("table") == TABLE:
                extractor.put("auxiliary", len(extractor.rows["auxiliary"]) + 1, item)


def validate(rows, *, namespace=None):
    payments, commands, ledgers, identities = set(), set(), set(), set()
    evidence = entries(rows)
    inherited = []
    for ref in rows.get("prior_reference", {}).values():
        if ref["kind"] == "auxiliary":
            item = loads(ref["document"])
            if isinstance(item, dict) and item.get("table") == TABLE:
                inherited.append(item)
    for item in evidence:
        _shape(item, "table id data")
        positive(item["id"])
        data = item["data"]
        _shape(data, FIELDS.replace("id ", "", 1) + " origin_namespace")
        doc = data["document"]
        _shape(doc, DOCUMENT_FIELDS)
        _uuid(data["origin_namespace"])
        _uuid(data["command_id"])
        _time(data["created_at"])
        for field in ("account_id", "ledger_id", "actor_id", "owner_epoch"):
            positive(data[field])
        positive(doc["tariff_id"])
        for field, limit in (("price_units", MAX_PRICE), ("energy_units", MAX_UNITS),
                             ("amount_cents", MAX_UNITS)):
            _check(type(doc[field]) is int and 1 <= doc[field] <= limit)
        _check(type(doc["version"]) is int and doc["version"] == 1
               and doc["currency"] == "MXN" and doc["verification"] == "owner_attested_settlement"
               and type(doc["evidence_digest"]) is str and HASH.fullmatch(doc["evidence_digest"])
               and all(type(doc[k]) is str and IDENTITY.fullmatch(doc[k])
                       for k in ("provider", "merchant", "payment_id")))
        key = digest({k: doc[k] for k in ("provider", "merchant", "payment_id")})
        identity = (data["origin_namespace"], item["id"])
        command = (data["origin_namespace"], data["command_id"])
        _check(data["payment_key"] == key and data["digest"] == digest(doc)
               and identity not in identities and command not in commands and key not in payments
               and data["ledger_id"] not in ledgers and doc["account_id"] == data["account_id"]
               and data["account_id"] in rows.get("account", {}) and doc["tariff_id"] in rows.get("tariff", {})
               and doc["price_units"] * doc["energy_units"] == doc["amount_cents"] * 10**6)
        ledger = rows.get("ledger", {}).get(data["ledger_id"])
        _check(ledger is not None and ledger["account_id"] == data["account_id"]
               and ledger["source"] == SOURCE and ledger["external_reference"] == key
               and ledger["delta_kwh"] == format(Decimal(doc["energy_units"]).scaleb(-4), ".4f")
               and ledger["amount_mxn"] == format(Decimal(doc["amount_cents"]).scaleb(-2), ".2f"))
        if namespace is not None and data["origin_namespace"] != namespace:
            _check(item in inherited)
        identities.add(identity)
        commands.add(command)
        payments.add(key)
        ledgers.add(data["ledger_id"])
    _check(ledgers == {pk for pk, row in rows.get("ledger", {}).items() if row["source"] == SOURCE})
    _check(all(item in evidence for item in inherited))

    from .generation_reversal import validate as validate_reversals

    validate_reversals(rows, namespace=namespace)

    from .generation_consumption import validate as validate_consumption

    validate_consumption(rows, namespace=namespace)
