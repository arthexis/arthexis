"""Archive posted reversals without restoring live refund authority."""
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID

from apps.configuration.codec import ConfigurationError, digest, loads
from apps.energy import payment_evidence, reversals, purchases
from apps.governance.services import GovernanceConflict
from apps.workflows.definitions import positive

from .generation import _shape, _uuid
from .generation_ocpp import _time

TABLE = "energy_energyreversalreceipt"
FIELDS = "id purchase_id ledger_id previous_id command_id actor_id owner_epoch document digest created_at"


def _check(condition):
    if not condition:
        raise ConfigurationError("Reversal receipt and ledger evidence differ.")


def entries(rows):
    return [item for item in rows.get("auxiliary", {}).values()
            if isinstance(item, dict) and item.get("table") == TABLE]


def inherited_entries(rows):
    for ref in rows.get("prior_reference", {}).values():
        if ref["kind"] == "auxiliary":
            item = loads(ref["document"])
            if isinstance(item, dict) and item.get("table") == TABLE:
                yield item


def extract(extractor, time, namespace):
    present = TABLE in extractor.tables
    applied = extractor.connection.execute(
        "SELECT 1 FROM django_migrations WHERE app='energy' AND name='0006_reversal_receipt'"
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
    for item in inherited_entries(extractor.rows):
        extractor.put("auxiliary", len(extractor.rows["auxiliary"]) + 1, item)


def validate(rows, *, namespace=None):
    from .generation_purchase import entries as purchase_entries

    evidence = entries(rows)
    inherited = list(inherited_entries(rows))
    purchases_by_id = {(item["data"]["origin_namespace"], item["id"]): item["data"]
                       for item in purchase_entries(rows)}
    chains, commands, identities, ledgers = {}, set(), set(), set()
    for item in evidence:
        _shape(item, "table id data")
        positive(item["id"])
        data = item["data"]
        _shape(data, FIELDS.replace("id ", "", 1) + " origin_namespace")
        origin = data["origin_namespace"]
        _uuid(origin)
        _uuid(data["command_id"])
        _time(data["created_at"])
        for key in ("purchase_id", "ledger_id", "actor_id", "owner_epoch"):
            positive(data[key])
        if data["previous_id"] is not None:
            positive(data["previous_id"])
        identity = (origin, item["id"])
        command = (origin, data["command_id"])
        _check(identity not in identities and command not in commands and data["ledger_id"] not in ledgers)
        _check(namespace is None or origin == namespace or item in inherited)
        identities.add(identity)
        commands.add(command)
        ledgers.add(data["ledger_id"])
        chains.setdefault((origin, data["purchase_id"]), []).append(item)
    _check(all(item in evidence for item in inherited))
    _check(ledgers == {pk for pk, row in rows.get("ledger", {}).items() if row["source"] == reversals.SOURCE})
    for key, chain in chains.items():
        _check(key in purchases_by_id and len(chain) <= reversals.LIMIT)
        purchase = purchases_by_id[key]
        _validate_chain(rows, key[1], purchase, chain)


def _validate_chain(rows, purchase_id, purchase, chain):
    previous = None
    original = SimpleNamespace(pk=purchase_id, digest=purchase["digest"], document=purchase["document"])
    for item in sorted(chain, key=lambda item: item["id"]):
        data = item["data"]
        doc = data["document"]
        _shape(doc, "version purchase_id purchase_digest previous_id previous_digest statement "
                    "statement_digest refund_delta_cents chargeback_delta_cents remaining_settled_cents "
                    "nominal_reversed_energy_units allocation_status payment_provider_verified")
        statement = doc["statement"]
        _shape(statement, " ".join(payment_evidence.FIELDS))
        _check(statement["currency"] == "MXN"
               and statement["status"] in ("partially_reversed", "reversed")
               and type(statement["observed_at"]) is int and 1 <= statement["observed_at"] <= 2**53-1
               and all(type(statement[k]) is int and 0 <= statement[k] <= purchases.MAX_UNITS
                       for k in payment_evidence.AMOUNTS)
               and all(statement[k] == original.document[k] for k in payment_evidence.IDENTITY_FIELDS)
               and statement["purchase_binding"] == payment_evidence.purchase_binding(original.document))
        result = payment_evidence._reconcile({"receipt_id": original.pk, "digest": original.digest,
                                               **original.document}, statement)
        try:
            expected = reversals._document(original, statement, result, previous)
        except GovernanceConflict as exc:
            raise ConfigurationError("Invalid archived reversal chain.") from exc
        _check(digest(doc) == data["digest"] == digest(expected)
               and data["previous_id"] == expected["previous_id"])
        ledger = rows.get("ledger", {}).get(data["ledger_id"])
        _check(ledger is not None and ledger["account_id"] == purchase["account_id"]
               and ledger["source"] == reversals.SOURCE and ledger["external_reference"] == data["digest"]
               and ledger["delta_kwh"] == "0.0000"
               and ledger["amount_mxn"] == format(-Decimal(expected["refund_delta_cents"]
                                       + expected["chargeback_delta_cents"]).scaleb(-2), ".2f"))
        previous = SimpleNamespace(pk=item["id"], digest=data["digest"], document=doc)
