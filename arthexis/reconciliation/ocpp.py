"""Secondary OCPP reconciliation records kept apart from core identities."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.utils.timezone import now

if TYPE_CHECKING:
    from arthexis.reconciliation.importer import _Importer


def _value(row: dict[str, Any], *names: str, default: Any = "") -> Any:
    return next(
        (row[name] for name in names if row.get(name) not in (None, "")), default
    )


def import_ocpp_records(importer: _Importer) -> None:
    """Import retained non-session OCPP state without legacy payload blobs."""
    from apps.ocpp.models import (
        CertificateRecord,
        ChargerVariable,
        ChargingProfile,
        MonitoringRecord,
        NotificationRecord,
        OperationalStatusRecord,
        Reservation,
    )

    for row in importer._rows("charging_profiles", "ocpp_chargingprofile"):
        charger = importer.chargers.get(_value(row, "charger_id", "charge_point_id"))
        remote_id = str(_value(row, "charging_profile_id", "remote_id", "id"))[:80]
        if charger and remote_id:
            ChargingProfile.objects.update_or_create(
                charger=charger,
                remote_id=remote_id,
                defaults={
                    "stack_level": int(_value(row, "stack_level", default=0)),
                    "purpose": str(_value(row, "purpose", default="TxProfile"))[:60],
                    "kind": str(_value(row, "kind", default="Absolute"))[:60],
                    "active": True,
                },
            )
            importer.report.count("charging_profiles")
    for row in importer._rows("reservations", "ocpp_cpreservation"):
        charger_id = _value(row, "charger_id", "charge_point_id")
        charger = importer.chargers.get(charger_id)
        remote_id = str(_value(row, "reservation_id", "remote_id", "id"))[:80]
        if charger and remote_id:
            Reservation.objects.update_or_create(
                remote_id=remote_id,
                defaults={
                    "charger": charger,
                    "connector": importer.connectors.get(
                        (charger_id, _value(row, "connector_id"))
                    ),
                    "id_tag": str(_value(row, "id_tag", "idTag", default="legacy"))[
                        :40
                    ],
                    "expires_at": _value(
                        row, "expiry_date", "expires_at", default=now()
                    ),
                    "status": str(_value(row, "status", default="pending"))[:30],
                },
            )
            importer.report.count("reservations")
    for row in importer._rows("charger_variables", "ocpp_chargervariable"):
        charger = importer.chargers.get(_value(row, "charger_id", "charge_point_id"))
        if charger:
            ChargerVariable.objects.update_or_create(
                charger=charger,
                component=str(_value(row, "component", default="Legacy"))[:120],
                variable=str(_value(row, "variable", "key", default="unknown"))[:120],
                attribute_type=str(_value(row, "attribute_type", default="Actual"))[
                    :30
                ],
                defaults={
                    "value": str(_value(row, "value", default="")),
                    "mutable": False,
                },
            )
            importer.report.count("charger_variables")
    for row in importer._rows("certificate_metadata", "certs_certificatebase"):
        charger = importer.chargers.get(_value(row, "charger_id", "charge_point_id"))
        fingerprint = str(_value(row, "fingerprint", "certificate_hash", default=""))
        if charger and fingerprint:
            CertificateRecord.objects.update_or_create(
                fingerprint=fingerprint[:128],
                defaults={
                    "charger": charger,
                    "certificate_type": str(
                        _value(row, "certificate_type", default="legacy")
                    )[:60],
                    "status": str(_value(row, "status", default="accepted"))[:40],
                },
            )
            importer.report.count("certificate_metadata")
    _import_events(
        importer, NotificationRecord, MonitoringRecord, OperationalStatusRecord
    )


def _import_events(
    importer: _Importer, notifications: object, monitoring: object, statuses: object
) -> None:
    for row in importer._rows("notifications", "ocpp_notificationrecord"):
        charger = importer.chargers.get(_value(row, "charger_id", "charge_point_id"))
        if charger:
            notifications.objects.get_or_create(
                charger=charger,
                action=str(_value(row, "action", "event_type", default="legacy"))[:80],
                received_at=_value(row, "received_at", "created_at", default=now()),
                defaults={"payload": {}},
            )
            importer.report.count("notifications")
    for row in importer._rows("monitoring", "ocpp_monitoringrecord"):
        charger = importer.chargers.get(_value(row, "charger_id", "charge_point_id"))
        if charger:
            monitoring.objects.get_or_create(
                charger=charger,
                event_type=str(_value(row, "event_type", default="legacy"))[:80],
                occurred_at=_value(row, "occurred_at", "created_at", default=now()),
                defaults={"payload": {}},
            )
            importer.report.count("monitoring")
    for row in importer._rows("operational_status", "ocpp_operationalstatusrecord"):
        charger = importer.chargers.get(_value(row, "charger_id", "charge_point_id"))
        kind = str(_value(row, "kind", default="firmware"))
        if charger and kind in {"diagnostics", "firmware", "log"}:
            statuses.objects.get_or_create(
                charger=charger,
                kind=kind,
                status=str(_value(row, "status", default="legacy"))[:80],
                occurred_at=_value(row, "occurred_at", "created_at", default=now()),
                defaults={"payload": {}},
            )
            importer.report.count("operational_status")


def import_generation_history(rows):
    """Strict fixture-only adapter using the existing legacy asset importer.

    Sessions and meter values retain exact observed evidence, including
    unknown meter values and distinct source sample identities. No existing
    legacy importer defaults are changed.
    """
    from apps.configuration.codec import ConfigurationError
    from apps.ocpp.models import Charger, MeterValue, OcppTransaction, StationModel, Connector
    from arthexis.reconciliation.importer import _Importer, ReconciliationReport

    if not any(rows.values()):
        return
    if any(model.objects.exists() for model in (Charger, StationModel, Connector, OcppTransaction, MeterValue)):
        raise ConfigurationError("OCPP fixture target must be empty.")

    class Source:
        def rows(self, *names):
            kind = {"core_stationmodel": "station", "ocpp_charger": "charger", "ocpp_connector": "connector"}[names[0]]
            result = []
            for pk, data in rows[kind].items():
                item = {"id": pk, **data}
                if kind == "charger":
                    item.update(active=False, station_model_id=data["station_model"])
                elif kind == "connector":
                    item["charger_id"] = data["charger"]
                result.append(item)
            return names[0], iter(result)

    report = ReconciliationReport("normalized-fixture", "", 0, False)
    importer = _Importer(Source(), report)
    importer.ocpp_assets()
    for pk, data in rows["charger"].items():
        charger = importer.chargers[pk]
        charger.node_id = data["node"]
        charger.save(update_fields=("node",))
    for pk, data in rows["session"].items():
        values = dict(data)
        values.pop("charger")
        values.pop("connector")
        values["account_id"] = values.pop("account", None)
        # Preserve source status in evidence; historical=True prevents a
        # pre-cutover session from becoming a live operational session.
        values["historical"] = True
        importer.transactions[pk] = OcppTransaction.objects.create(
            pk=pk, charger=importer.chargers[data["charger"]],
            connector=importer.connectors.get((data["charger"], rows["connector"][data["connector"]]["number"])) if data["connector"] else None,
            **values,
        )
    for pk, data in rows["meter"].items():
        MeterValue.objects.create(pk=pk, transaction=importer.transactions[data["transaction"]],
                                  **{key: value for key, value in data.items() if key != "transaction"})
