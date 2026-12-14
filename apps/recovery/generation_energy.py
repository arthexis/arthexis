"""Inactive native financial identities; card and authorization history stays archival."""

from django.db import connection

from apps.configuration.codec import ConfigurationError
from apps.energy.models import CustomerAccount, EnergyTariff, LedgerEntry, EnergyPurchaseReceipt, EnergyReversalReceipt, EnergyConsumptionReceipt
from arthexis.reconciliation.generation_energy import validate

from .restore import _insert_revision


def restore_energy(rows):
    data = validate(rows)
    from arthexis.reconciliation.generation_purchase import validate as validate_purchases

    validate_purchases(rows)
    for pk, item in data["tariff"].items():
        _insert_revision(EnergyTariff, pk=pk, **{**item, "active": False})
    for pk, item in data["account"].items():
        _insert_revision(CustomerAccount, pk=pk, **{**item, "active": False, "user_id": None})
        CustomerAccount.objects.filter(pk=pk).update(created_at=item["created_at"])
    for pk, item in data["ledger"].items():
        _insert_revision(LedgerEntry, pk=pk, **item)
        LedgerEntry.objects.filter(pk=pk).update(occurred_at=item["occurred_at"])


def verify_energy(rows):
    if EnergyConsumptionReceipt.objects.exists():
        raise ConfigurationError("Consumption receipt requires consumption-aware recovery.")
    if EnergyReversalReceipt.objects.exists():
        raise ConfigurationError("Reversal receipt requires reversal-aware recovery.")
    if EnergyPurchaseReceipt.objects.exists():
        raise ConfigurationError("Purchase receipt requires archival recovery; native target receipt is unexpected.")
    with connection.cursor() as cursor:
        if any(name.startswith("cards_") for name in connection.introspection.table_names(cursor)):
            raise ConfigurationError("Retired credential schema remains.")
        fields = connection.introspection.get_table_description(cursor, CustomerAccount._meta.db_table)
        if "ocpp_id_tag" in {field.name for field in fields}:
            raise ConfigurationError("Retired protocol tag remains.")
    data = validate(rows)
    from arthexis.reconciliation.generation_purchase import validate as validate_purchases

    validate_purchases(rows)
    for kind, model in (("tariff", EnergyTariff), ("account", CustomerAccount), ("ledger", LedgerEntry)):
        actual = {}
        for obj in model.objects.all():
            item = data[kind].get(obj.pk)
            if item is None:
                raise ConfigurationError("Unexpected imported energy identity.")
            expected = dict(item)
            if kind in ("tariff", "account"):
                expected["active"] = False
            if kind == "account":
                expected["user_id"] = None
            fields = {}
            for field in expected:
                value = getattr(obj, field)
                if hasattr(value, "isoformat"):
                    value = value.isoformat().replace("+00:00", "Z")
                elif hasattr(value, "as_tuple"):
                    value = format(value, ".2f" if field == "amount_mxn" else ".4f")
                fields[field] = value
            if fields != expected:
                raise ConfigurationError("Imported energy evidence differs.")
            actual[obj.pk] = fields
        if set(actual) != set(data[kind]):
            raise ConfigurationError("Imported energy counts differ.")
