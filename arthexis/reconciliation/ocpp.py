"""Former normalized fixture writer for accepted historical compatibility."""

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
