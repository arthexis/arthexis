from django.contrib import admin

from arthexis.admin_evidence import EvidenceAdmin

from apps.ocpp.models import (
    Charger,
    ChargerConnection,
    ChargerVariable,
    Connector,
    StationModel,
)


@admin.register(StationModel)
class StationModelAdmin(EvidenceAdmin):
    list_display = ("vendor", "model", "preferred_protocol")
    search_fields = ("vendor", "family", "model")


@admin.register(Charger)
class ChargerAdmin(EvidenceAdmin):
    list_display = (
        "identity",
        "station_model",
        "node",
        "protocol_mode",
        "authorization_mode",
        "enrolled_at",
        "active",
    )
    list_filter = ("active", "protocol_mode", "authorization_mode")
    search_fields = ("identity",)
    exclude = ("connection_token_hash",)


@admin.register(ChargerConnection)
class ChargerConnectionAdmin(EvidenceAdmin):
    list_display = ("charger", "protocol", "connected_at")
    search_fields = ("charger__identity",)


@admin.register(Connector)
class ConnectorAdmin(EvidenceAdmin):
    list_display = ("charger", "number", "status")
    list_filter = ("status",)


@admin.register(ChargerVariable)
class ChargerVariableAdmin(EvidenceAdmin):
    list_display = ("charger", "component", "variable", "attribute_type", "mutable")
    list_filter = ("attribute_type", "mutable")
    search_fields = ("component", "variable")
