"""Explicit historical energy and card mapping; no credential columns selected."""

from decimal import Decimal, InvalidOperation

from apps.configuration.codec import ConfigurationError
from apps.workflows.definitions import positive

from .generation import _shape
from .generation_ocpp import _check, _text, _time

KINDS = ("tariff", "account", "ledger", "card", "authorization")
SPECS = {
    "tariff": ("energy_energytariff", "code price_mxn_per_kwh active"),
    "account": ("energy_customeraccount", "key name tariff_id user_id balance_kwh active created_at"),
    "ledger": ("energy_ledgerentry", "account_id delta_kwh amount_mxn source external_reference occurred_at"),
    # external_id can literally be the presented RFID. Even a hash of a
    # short tag permits enumeration. Use only source-scoped primary keys.
    "card": ("cards_cardcredential", "account_id user_id active auto_learned created_at"),
    "authorization": ("cards_authorizationattempt", "card_id accepted occurred_at"),
}


def _amount(value, places, digits, *, optional=False):
    if value is None and optional:
        return
    _check(type(value) is str and len(value) <= 20)
    try:
        number = Decimal(value)
        _check(number.is_finite() and abs(number) < 10**(digits - places)
               and value == format(number, f".{places}f")
               and number == number.quantize(Decimal(1).scaleb(-places)))
    except (InvalidOperation, ValueError) as exc:
        raise ConfigurationError("Invalid retained energy amount.") from exc


def extract(extractor, time):
    for kind, (table, fields) in SPECS.items():
        if kind in ("card", "authorization") and extractor.retired_cards:
            continue
        for row in extractor.select(table, "id " + fields):
            pk = row.pop("id")
            for field, value in row.items():
                if field in ("active", "auto_learned", "accepted"):
                    _check(type(value) is int and value in (0, 1))
                    row[field] = bool(value)
                elif field.endswith("_at"):
                    row[field] = time(value)
                elif field in ("price_mxn_per_kwh", "balance_kwh", "delta_kwh", "amount_mxn") and value is not None:
                    places = 2 if field == "amount_mxn" else 4
                    number = Decimal(str(value))
                    _check(number.is_finite() and number == number.quantize(Decimal(1).scaleb(-places)))
                    row[field] = format(number, f".{places}f")
            extractor.put(kind, pk, row)


def validate(rows):
    data = {kind: rows.get(kind, {}) for kind in KINDS}
    for kind, items in data.items():
        for pk, row in items.items():
            positive(pk)
            _shape(row, SPECS[kind][1])
            for field in ("active", "auto_learned", "accepted"):
                if field in row:
                    _check(type(row[field]) is bool)
            for field in ("created_at", "occurred_at"):
                if field in row:
                    _time(row[field])
            if row.get("user_id") is not None:
                positive(row["user_id"])
    for row in data["tariff"].values():
        _text(row["code"], 60)
        _amount(row["price_mxn_per_kwh"], 4, 10)
    _check(len({row["code"] for row in data["tariff"].values()}) == len(data["tariff"]))
    for row in data["account"].values():
        _text(row["key"], 80)
        _text(row["name"], 160)
        _amount(row["balance_kwh"], 4, 12)
        if row["tariff_id"] is not None:
            positive(row["tariff_id"])
            _check(row["tariff_id"] in data["tariff"])
    _check(len({row["key"] for row in data["account"].values()}) == len(data["account"]))
    for row in data["ledger"].values():
        positive(row["account_id"])
        _check(row["account_id"] in data["account"])
        _amount(row["delta_kwh"], 4, 12)
        _amount(row["amount_mxn"], 2, 12, optional=True)
        _text(row["source"], 40)
        _text(row["external_reference"], 120, blank=True)
    for row in data["card"].values():
        if row["account_id"] is not None:
            positive(row["account_id"])
            _check(row["account_id"] in data["account"])
    for row in data["authorization"].values():
        if row["card_id"] is not None:
            positive(row["card_id"])
            _check(row["card_id"] in data["card"])
    return data
