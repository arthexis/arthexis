"""Archive attributed consumption without restoring allocation authority."""
from uuid import UUID

from apps.configuration.codec import ConfigurationError, digest, loads
from apps.energy import consumption, purchases
from apps.workflows.definitions import positive

from .generation import _shape, _uuid
from .generation_ocpp import _time

TABLE = "energy_energyconsumptionreceipt"
FIELDS = "id session_key command_id account_id actor_id owner_epoch document digest created_at"


def _check(condition):
    if not condition:
        raise ConfigurationError("Consumption receipt evidence differs.")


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
        "SELECT 1 FROM django_migrations WHERE app='energy' AND name='0007_consumption_receipt'"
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
    evidence, inherited = entries(rows), list(inherited_entries(rows))
    identities, commands, sessions = set(), set(), set()
    for item in evidence:
        _shape(item, "table id data")
        positive(item["id"])
        data = item["data"]
        _shape(data, FIELDS.replace("id ", "", 1) + " origin_namespace")
        origin = data["origin_namespace"]
        _uuid(origin)
        _uuid(data["command_id"])
        _time(data["created_at"])
        for field in ("account_id", "actor_id", "owner_epoch"):
            positive(data[field])
        identity, command = (origin, item["id"]), (origin, data["command_id"])
        _check(identity not in identities and command not in commands and data["session_key"] not in sessions)
        _check(namespace is None or origin == namespace or item in inherited)
        _validate_document(rows, data)
        identities.add(identity)
        commands.add(command)
        sessions.add(data["session_key"])
    _check(all(item in evidence for item in inherited))


def _validate_document(rows, data):
    doc = data["document"]
    _shape(doc, "version report attribution verification provider_verified allocation_status credit_mutation_authorized")
    report, attribution = doc["report"], doc["attribution"]
    _shape(report, " ".join(consumption.REPORT_FIELDS))
    _shape(attribution, " ".join(consumption.ATTRIBUTION_FIELDS))
    account = rows.get("account", {}).get(data["account_id"])
    _check(account is not None and attribution["account_id"] == data["account_id"]
           and attribution["account_key"] == account["key"]
           and attribution["namespace"] == data["origin_namespace"]
           and consumption._identity(attribution["authority"])
           and consumption._identity(report["source"])
           and consumption._hash(report["session_ref"]) and consumption._hash(report["revision"])
           and report["status"] == "finalized"
           and type(report["energy_units"]) is int and 0 <= report["energy_units"] <= purchases.MAX_UNITS
           and all(type(value) is int and 0 < value <= 2**53-1 for value in
                   (report["ended_at"], report["observed_at"], attribution["observed_at"]))
           and report["ended_at"] <= report["observed_at"]
           and attribution["report_digest"] == digest(report)
           and data["session_key"] == digest({"source": report["source"], "session_ref": report["session_ref"]})
           and type(doc["version"]) is int and doc["version"] == 1
           and doc["verification"] == "dual_fixture_authenticated"
           and doc["provider_verified"] is False and doc["credit_mutation_authorized"] is False
           and doc["allocation_status"] == "unresolved" and digest(doc) == data["digest"])
