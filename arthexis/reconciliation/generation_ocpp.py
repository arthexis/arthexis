"""Strict retained OCPP subset for disposable generation fixtures.

Existing legacy importer owns the asset transformation. This adapter adds
exact historical session/meter preservation without copying charger
credentials, live connections, protocol operations or authority.
"""

from datetime import datetime
from decimal import Decimal, InvalidOperation

from apps.configuration.codec import ConfigurationError
from apps.workflows.definitions import positive

from .generation import _shape


SHAPES = {
    "station": "vendor family model preferred_protocol",
    "charger": "identity station_model node active",
    "connector": "charger number status",
    "session": "charger connector remote_id started_at stopped_at last_activity_at historical recovery_state meter_start meter_stop energy_kwh meter_evidence_revision energy_derived_revision recovery_cleared_at recovery_clear_reason",
    "meter": "transaction sampled_at value measurand unit multiplier source_fingerprint",
}


def _check(condition):
    if not condition:
        raise ConfigurationError("Unsupported or ambiguous retained OCPP mapping.")


def _text(value, limit, *, blank=False):
    _check(type(value) is str and (blank or bool(value)) and len(value) <= limit)


def _time(value, *, optional=False):
    if value is None and optional:
        return
    _check(type(value) is str)
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        _check(stamp.tzinfo is not None and stamp.utcoffset().total_seconds() == 0)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ConfigurationError("Invalid retained OCPP timestamp.") from exc


def _decimal(value, *, optional=False):
    if value is None and optional:
        return
    _check(type(value) is str and len(value) <= 20)
    try:
        number = Decimal(value)
        _check(number.is_finite() and abs(number) < 10**10 and number == number.quantize(Decimal("0.0001"))
               and value == format(number, ".4f"))
    except (InvalidOperation, ValueError) as exc:
        raise ConfigurationError("Invalid retained OCPP decimal.") from exc


def validate_ocpp(rows):
    by_kind = {kind: {} for kind in SHAPES}
    for row in rows.values():
        _shape(row, "kind id data")
        kind = row["kind"]
        _check(kind in SHAPES)
        positive(row["id"])
        _check(row["id"] not in by_kind[kind])
        _shape(row["data"], SHAPES[kind])
        by_kind[kind][row["id"]] = row["data"]
    for data in by_kind["station"].values():
        _text(data["vendor"], 120)
        _text(data["model"], 120)
        _text(data["family"], 120, blank=True)
        _check(data["preferred_protocol"] in ("ocpp1.6", "ocpp2.0.1"))
    _unique(by_kind["station"], lambda d: (d["vendor"], d["model"]))
    for data in by_kind["charger"].values():
        _text(data["identity"], 120)
        _check(data["station_model"] is None or data["station_model"] in by_kind["station"])
        if data["node"] is not None:
            positive(data["node"])
        _check(type(data["active"]) is bool)
    _unique(by_kind["charger"], lambda d: d["identity"])
    for data in by_kind["connector"].values():
        _check(data["charger"] in by_kind["charger"] and type(data["number"]) is int and 1 <= data["number"] <= 32767)
        _text(data["status"], 30)
    _unique(by_kind["connector"], lambda d: (d["charger"], d["number"]))
    for data in by_kind["session"].values():
        _check(data["charger"] in by_kind["charger"])
        connector = data["connector"]
        _check(connector is None or (connector in by_kind["connector"] and by_kind["connector"][connector]["charger"] == data["charger"]))
        _text(data["remote_id"], 80)
        for key in ("started_at", "last_activity_at"):
            _time(data[key])
        for key in ("stopped_at", "recovery_cleared_at"):
            _time(data[key], optional=True)
        _check(type(data["historical"]) is bool and data["recovery_state"] in ("active", "unresolved", "cleared", "completed")
               and (data["stopped_at"] is not None) == (data["recovery_state"] == "completed"))
        for key in ("meter_start", "meter_stop", "energy_kwh"):
            _decimal(data[key], optional=True)
        for key in ("meter_evidence_revision", "energy_derived_revision"):
            _check(type(data[key]) is int and 0 <= data[key] <= 2**53 - 1)
        _check(data["energy_derived_revision"] <= data["meter_evidence_revision"])
        _text(data["recovery_clear_reason"], 240, blank=True)
    _unique(by_kind["session"], lambda d: d["remote_id"])
    for data in by_kind["meter"].values():
        _check(data["transaction"] in by_kind["session"])
        _time(data["sampled_at"])
        _decimal(data["value"])
        _text(data["measurand"], 60)
        _text(data["unit"], 12)
        _check(type(data["multiplier"]) is int and -32768 <= data["multiplier"] <= 32767)
        _text(data["source_fingerprint"], 64, blank=True)
    _unique({pk: data for pk, data in by_kind["meter"].items() if data["source_fingerprint"]},
            lambda d: (d["transaction"], d["source_fingerprint"]))
    return by_kind


def _unique(rows, key):
    _check(len({key(value) for value in rows.values()}) == len(rows))
