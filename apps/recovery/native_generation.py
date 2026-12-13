"""Restore only inert native identities and historical OCPP records."""

from apps.configuration.codec import ConfigurationError
from apps.configuration.models import Record
from apps.nodes.models import Node, NodeLink
from apps.ocpp.models import Charger, Connector, MeterValue, OcppTransaction, StationModel
from arthexis.reconciliation.generation_ocpp import NATIVE_OCPP, SHAPES, validate_ocpp

from .restore import _insert_revision


def restore_nodes(rows):
    for pk, item in rows.get("node", {}).items():
        # Retain the node's stable logical identity, not device enrollment.
        _insert_revision(Node, pk=pk, **{**item, "active": False})
    return {item["record"]: item["node"] for item in rows.get("extension", {}).values()}


def restore_ocpp(rows):
    from arthexis.reconciliation.ocpp import import_generation_history
    from apps.ocpp.models import OcppPolicy

    mapped = validate_ocpp(rows["ocpp"], accounts=rows.get("account", {}))
    import_generation_history({kind: mapped[kind] for kind in NATIVE_OCPP})
    # The ordinary default is open admission. A disposable restored clone
    # must not inherit it even if someone later starts its OCPP process.
    OcppPolicy.objects.create(pk=1, charger_admission_mode="restricted", protocol_mode="restricted", card_mode="restricted")


def _value(model, field):
    value = getattr(model, field)
    if hasattr(value, "isoformat"):
        return value.isoformat().replace("+00:00", "Z")
    if hasattr(value, "as_tuple"):
        return format(value, ".4f")
    return value


def verify_native(rows, *, archive_only=False):
    nodes = {row.pk: {"identifier": row.identifier, "display_name": row.display_name, "role": row.role,
                      "active": row.active} for row in Node.objects.all()}
    expected = {pk: {**item, "active": False} for pk, item in rows.get("node", {}).items()}
    if nodes != expected or NodeLink.objects.exists():
        raise ConfigurationError("Imported node identity or authority differs.")
    extensions = dict(Record.objects.exclude(native_node=None).values_list("pk", "native_node_id"))
    if extensions != {item["record"]: item["node"] for item in rows.get("extension", {}).values()}:
        raise ConfigurationError("Imported node extension differs.")
    if archive_only:
        from django.apps import apps

        validate_ocpp(rows["ocpp"], accounts=rows.get("account", {}))
        if any(model.objects.exists() for model in apps.get_app_config("ocpp").get_models()):
            raise ConfigurationError("Archive-only target has native OCPP records.")
        return
    by_kind = validate_ocpp(rows["ocpp"], accounts=rows.get("account", {}))
    # Legacy asset mapping resolves stable identities, not transient target PKs.
    stations = {pk: StationModel.objects.filter(vendor=data["vendor"], model=data["model"]).first()
                for pk, data in by_kind["station"].items()}
    chargers = {pk: Charger.objects.filter(identity=data["identity"]).first()
                for pk, data in by_kind["charger"].items()}
    if any(item is None for item in (*stations.values(), *chargers.values())):
        raise ConfigurationError("Imported OCPP asset missing.")
    connectors = {pk: Connector.objects.filter(charger=chargers[data["charger"]], number=data["number"]).first()
                  for pk, data in by_kind["connector"].items()}
    sessions = {pk: OcppTransaction.objects.filter(remote_id=data["remote_id"]).first()
                for pk, data in by_kind["session"].items()}
    if any(item is None for item in (*connectors.values(), *sessions.values())):
        raise ConfigurationError("Imported OCPP history missing.")
    meters = {pk: MeterValue.objects.filter(pk=pk).first() for pk in by_kind["meter"]}
    maps = {"station": stations, "charger": chargers, "connector": connectors, "session": sessions, "meter": meters}
    models = {"station": StationModel, "charger": Charger, "connector": Connector, "session": OcppTransaction, "meter": MeterValue}
    for kind in NATIVE_OCPP:
        items = by_kind[kind]
        if models[kind].objects.count() != len(items):
            raise ConfigurationError("Imported OCPP count differs.")
        for pk, data in items.items():
            obj = maps[kind][pk]
            if obj is None:
                raise ConfigurationError("Imported OCPP record missing.")
            expected = dict(data)
            if kind == "station" and obj.integration_notes:
                raise ConfigurationError("Unexpected station integration notes.")
            if kind == "charger":
                expected.update(active=False, station_model=stations[data["station_model"]].pk if data["station_model"] else None)
                if (obj.connection_token_hash or obj.enrolled_at or obj.authority_cutover_at or obj.connected_at
                        or obj.protocol_mode != "restricted" or obj.authorization_mode != "restricted"):
                    raise ConfigurationError("Imported charger gained live authority.")
            elif kind == "connector":
                expected["charger"] = chargers[data["charger"]].pk
            elif kind == "session":
                expected.update(historical=True, charger=chargers[data["charger"]].pk,
                                connector=connectors[data["connector"]].pk if data["connector"] else None)
                if obj.id_tag or obj.account_id != data.get("account"):
                    raise ConfigurationError("Imported session gained credential association.")
            elif kind == "meter":
                expected["transaction"] = sessions[data["transaction"]].pk
            references = {"station_model", "node", "charger", "connector", "transaction", "account"}
            actual = {field: _value(obj, field + "_id" if field in references else field) for field in (SHAPES[kind].split() + (["account"] if kind == "session" and "account" in data else []))}
            if actual != expected:
                raise ConfigurationError("Imported OCPP values or references differ.")
    from django.apps import apps
    from apps.ocpp.models import OcppPolicy

    if list(OcppPolicy.objects.values_list("pk", "charger_admission_mode", "protocol_mode", "card_mode")) != [(1, "restricted", "restricted", "restricted")]:
        raise ConfigurationError("Restored OCPP policy is not restricted.")
    if any(model.objects.exists() for model in apps.get_app_config("ocpp").get_models() if model not in (*models.values(), OcppPolicy)):
        raise ConfigurationError("Unexpected OCPP authority or operational data.")
