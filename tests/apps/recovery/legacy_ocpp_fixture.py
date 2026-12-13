"""Former normalized fixture writer for accepted historical compatibility."""

def import_generation_history(rows):
    """Construct the exact inert projection expected by historical receipts."""
    from apps.ocpp.models import Charger, Connector, MeterValue, OcppTransaction, StationModel

    stations = {pk: StationModel.objects.create(**data) for pk, data in rows["station"].items()}
    chargers = {}
    for pk, data in rows["charger"].items():
        values = {**data, "active": False}
        values["station_model"] = stations[values["station_model"]] if values["station_model"] else None
        values["node_id"] = values.pop("node")
        chargers[pk] = Charger.objects.create(**values)
    connectors = {pk: Connector.objects.create(charger=chargers[data["charger"]],
                  number=data["number"], status=data["status"])
                  for pk, data in rows["connector"].items()}
    sessions = {}
    for pk, data in rows["session"].items():
        values = {**data, "historical": True}
        values["charger"] = chargers[values["charger"]]
        values["connector"] = connectors[values["connector"]] if values["connector"] else None
        values["account_id"] = values.pop("account", None)
        sessions[pk] = OcppTransaction.objects.create(pk=pk, **values)
    for pk, data in rows["meter"].items():
        MeterValue.objects.create(pk=pk, **{**data, "transaction": sessions[data["transaction"]]})



def seed_legacy_receipt(target, args, report, old_mapping):
    """Build a pre-retirement receipt solely in a disposable test database."""
    from django.db import connection
    from unittest.mock import patch
    from apps.configuration.codec import ConfigurationError, canonical_json, digest
    from apps.ocpp.models import OcppPolicy
    from arthexis.reconciliation.generation import inspect
    from arthexis.reconciliation.generation_ocpp import NATIVE_OCPP, validate_ocpp

    current, archive, rows = inspect(args["source"], args["expected_sha256"])
    assert current == report
    old_report = {**report, "mapping": old_mapping}
    old_digest = digest(old_report)
    # A fresh old-format plan must fail even if its digest matches.
    with patch("arthexis.reconciliation.generation.inspect", return_value=(old_report, archive, rows)):
        try:
            target.apply_locally(**{**args, "expected_plan_digest": old_digest})
        except ConfigurationError as exc:
            assert "Retired mapping" in str(exc)
        else:
            raise AssertionError("Retired mapping created a receipt")
    row = target.apply_locally(**args)
    mapped = validate_ocpp(rows["ocpp"], accounts=rows.get("account", {}))
    import_generation_history({kind: mapped[kind] for kind in NATIVE_OCPP})
    OcppPolicy.objects.create(pk=1, charger_admission_mode="restricted",
                              protocol_mode="restricted", card_mode="restricted")
    # Synthetic fixture representing an already-accepted historical version.
    # The production immutable receipt API is intentionally not bypassed there.
    with connection.cursor() as cursor:
        cursor.execute("UPDATE recovery_generationimport SET mapping=%s, report=%s, report_digest=%s, plan_digest=%s WHERE id=%s",
                       [old_mapping, canonical_json(old_report), old_digest, old_digest, row.pk])
    row.event.payload = {"source_sha256": row.source_digest, "plan_digest": old_digest}
    row.event.save(update_fields=["payload"])
    row.refresh_from_db()
    return row, old_report, {**args, "expected_plan_digest": old_digest}
