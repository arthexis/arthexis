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


NATIVE_OCPP = ("station", "charger", "connector", "session", "meter")

SHAPES = {
    "station": "vendor family model preferred_protocol",
    "charger": "identity station_model node active",
    "connector": "charger number status",
    "session": "charger connector remote_id started_at stopped_at last_activity_at historical recovery_state meter_start meter_stop energy_kwh meter_evidence_revision energy_derived_revision recovery_cleared_at recovery_clear_reason",
    "meter": "transaction sampled_at value measurand unit multiplier source_fingerprint",
    "profile": "charger remote_id stack_level purpose kind active updated_at",
    "reservation": "charger connector remote_id expires_at status updated_at",
    "variable": "charger component variable attribute_type mutable updated_at",
    "certificate": "charger certificate_type fingerprint status expires_at updated_at",
    "notification": "charger action reported_at received_at",
    "monitoring": "charger component variable severity event_type reported_at occurred_at",
    "status": "charger kind status source_action reported_at occurred_at",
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


def validate_ocpp(rows, *, accounts=None):
    accounts = accounts or {}
    by_kind = {kind: {} for kind in SHAPES}
    for row in rows.values():
        _shape(row, "kind id data")
        kind = row["kind"]
        _check(kind in SHAPES)
        positive(row["id"])
        _check(row["id"] not in by_kind[kind])
        _shape(row["data"], SHAPES[kind] + (" account" if kind == "session" and "account" in row["data"] else ""))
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
        if data.get("account") is not None:
            positive(data["account"])
            _check(data["account"] in accounts)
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
    # These legacy-retained metadata classes have no safe native historical
    # mode. Preserve identities, status and timestamps only in immutable
    # references. Never synthesize a blank credential or live reservation.
    for kind in SHAPES.keys() - set(NATIVE_OCPP):
        for data in by_kind[kind].values():
            _check(data["charger"] in by_kind["charger"] or (kind == "certificate" and data["charger"] is None))
            for field in ("updated_at", "received_at", "occurred_at"):
                if field in data:
                    _time(data[field])
            for field in ("reported_at", "expires_at"):
                if field in data:
                    _time(data[field], optional=field != "expires_at" or kind == "certificate")
    for data in by_kind["profile"].values():
        _text(data["remote_id"], 80)
        _text(data["purpose"], 60)
        _text(data["kind"], 60)
        _check(type(data["stack_level"]) is int and 0 <= data["stack_level"] <= 32767 and type(data["active"]) is bool)
    _unique(by_kind["profile"], lambda d: (d["charger"], d["remote_id"]))
    for data in by_kind["reservation"].values():
        _text(data["remote_id"], 80)
        _text(data["status"], 30)
        _check(data["connector"] is None or (data["connector"] in by_kind["connector"] and by_kind["connector"][data["connector"]]["charger"] == data["charger"]))
    _unique(by_kind["reservation"], lambda d: d["remote_id"])
    for data in by_kind["variable"].values():
        for field in ("component", "variable"):
            _text(data[field], 120)
        _text(data["attribute_type"], 30)
        _check(type(data["mutable"]) is bool)
    _unique(by_kind["variable"], lambda d: (d["charger"], d["component"], d["variable"], d["attribute_type"]))
    for data in by_kind["certificate"].values():
        _text(data["certificate_type"], 60)
        _text(data["fingerprint"], 128)
        _text(data["status"], 40)
    _unique(by_kind["certificate"], lambda d: d["fingerprint"])
    for data in by_kind["notification"].values():
        _text(data["action"], 80)
    for data in by_kind["monitoring"].values():
        _text(data["component"], 120, blank=True)
        _text(data["variable"], 120, blank=True)
        _text(data["event_type"], 80)
        _check(data["severity"] is None or (type(data["severity"]) is int and -2**31 <= data["severity"] < 2**31))
    for data in by_kind["status"].values():
        _check(data["kind"] in ("diagnostics", "firmware", "log"))
        _text(data["status"], 80)
        _text(data["source_action"], 80, blank=True)
    return by_kind


def _unique(rows, key):
    _check(len({key(value) for value in rows.values()}) == len(rows))
