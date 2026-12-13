"""Classification of remaining native OCPP/sigil metadata.

No raw protocol payload, replay cache, secret, live policy or enrollment is
restored. Historical references are not part of runtime OCPP authority.
"""

from datetime import datetime
from uuid import UUID

from apps.configuration.codec import ConfigurationError
from apps.workflows.definitions import positive

from .generation import _shape

SPECS = {
    "ocpp_meterreadingbatch": "charger_id protocol evse_id reported_at received_at",
    "ocpp_compatibilityevidence": "charger_id kind protocol action observed_at",
    "ocpp_chargertimelineprogress": "charger_id state newest_event_at last_received_at historical_events_seen observed_events updated_at",
    "ocpp_protocoloperation": "charger_id version direction action unique_id status recovery_policy attempt_count first_attempt_at last_attempt_at created_at completed_at reconciliation_checked_at reconciled_at reconciliation_resolution",
    "ocpp_ocpppolicy": "charger_admission_mode protocol_mode card_mode updated_at",
    "sigils_sigilroot": "prefix context_type content_type_id user_safe active",
}
OPTIONAL_TIMES = {"reported_at", "newest_event_at", "last_received_at", "first_attempt_at", "last_attempt_at", "completed_at", "reconciliation_checked_at", "reconciled_at"}
COUNTERS = {"historical_events_seen", "observed_events", "attempt_count", "evse_id"}


def _check(condition):
    if not condition:
        raise ConfigurationError("Invalid retained auxiliary metadata.")


def extract(extractor, time):
    for table, fields in SPECS.items():
        if table.startswith("ocpp_") and extractor.retired_ocpp:
            continue
        for row in extractor.select(table, "id " + fields):
            pk = row.pop("id")
            for key, value in row.items():
                if key.endswith("_at"):
                    row[key] = time(value)
                elif key == "unique_id":
                    row[key] = str(UUID(value))
                elif key in ("active", "user_safe"):
                    _check(type(value) is int and value in (0, 1))
                    row[key] = bool(value)
            if table == "sigils_sigilroot":
                ct = row.pop("content_type_id")
                value = None
                if ct is not None:
                    found = extractor.connection.execute("SELECT app_label, model FROM django_content_type WHERE id=?", (ct,)).fetchone()
                    _check(found is not None)
                    value = {"app_label": found["app_label"], "model": found["model"]}
                row["content_type"] = value
            extractor.put("auxiliary", len(extractor.rows["auxiliary"]) + 1,
                          {"table": table, "id": pk, "data": row})


def validate(rows, chargers):
    seen, timeline, operations, sigils = set(), set(), set(), set()
    from .generation_purchase import TABLE as PURCHASE_TABLE
    from .generation_reversal import TABLE as REVERSAL_TABLE
    from .generation_consumption import TABLE as CONSUMPTION_TABLE

    for item in rows.get("auxiliary", {}).values():
        if isinstance(item, dict) and item.get("table") in (PURCHASE_TABLE, REVERSAL_TABLE, CONSUMPTION_TABLE):
            continue  # Validated against the financial ledger by generation_purchase.
        _shape(item, "table id data")
        table, pk = item["table"], item["id"]
        positive(pk)
        _check(table in SPECS and (table, pk) not in seen)
        seen.add((table, pk))
        data = item["data"]
        fields = SPECS[table].replace("content_type_id", "content_type")
        _shape(data, fields)
        for key, value in data.items():
            if key == "charger_id":
                if value is None and table == "ocpp_compatibilityevidence":
                    continue
                positive(value)
                _check(value in chargers)
            elif key.endswith("_at"):
                if value is None and key in OPTIONAL_TIMES:
                    continue
                _check(type(value) is str and value.endswith("Z"))
                stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
                _check(stamp.tzinfo is not None and stamp.utcoffset().total_seconds() == 0)
            elif key in COUNTERS:
                _check((value is None and key == "evse_id") or (type(value) is int and 0 <= value <= 2**53 - 1))
            elif key == "unique_id":
                _check(type(value) is str and str(UUID(value)) == value and value not in operations)
                operations.add(value)
            elif key in ("active", "user_safe"):
                _check(type(value) is bool)
            elif key == "content_type":
                if value is not None:
                    _shape(value, "app_label model")
                    _check(all(type(part) is str and 1 <= len(part) <= 100 for part in value.values()))
            else:
                _check(type(value) is str and len(value) <= 120)
        if table == "ocpp_ocpppolicy":
            _check(pk == 1 and all(data[key] in ("open", "restricted") for key in ("charger_admission_mode", "protocol_mode", "card_mode")))
        elif table == "ocpp_chargertimelineprogress":
            _check(data["charger_id"] not in timeline and data["state"] in ("unknown", "historical", "catching_up", "live"))
            timeline.add(data["charger_id"])
        elif table == "ocpp_protocoloperation":
            _check(data["direction"] in ("charge_point_to_csms", "csms_to_charge_point")
                   and data["status"] in ("pending", "delivering", "recovery_required", "completed", "errored", "timed_out", "disconnected")
                   and data["recovery_policy"] in ("safe_retry", "reconcile", "manual")
                   and data["reconciliation_resolution"] in ("", "achieved", "not_achieved", "irrelevant"))
        elif table == "sigils_sigilroot":
            _check(bool(data["prefix"]) and data["prefix"] not in sigils)
            sigils.add(data["prefix"])
