from django.db import migrations


def require_empty_protocol_schema(apps, schema_editor):
    alias = schema_editor.connection.alias
    for model in apps.get_app_config("ocpp").get_models():
        if model.objects.using(alias).exists():
            raise RuntimeError("Technical OCPP history requires verified external custody before retirement.")
    receipt = apps.get_model("recovery", "GenerationImport")
    if receipt.objects.using(alias).exclude(mapping__in=(
        "normalized-fixture-1-to-2-v4", "normalized-fixture-1-to-2-v5",
        "native-fixture-2-to-2-v4",
    )).exists():
        raise RuntimeError("Legacy native migration receipts require verified external custody before retirement.")


class Migration(migrations.Migration):
    dependencies = [
        ("ocpp", "0027_ocpp_permissiveness_defaults"),
        ("energy", "0004_retire_protocol_tag"),
        ("recovery", "0002_generation_import"),
    ]
    operations = [
        migrations.RunPython(require_empty_protocol_schema, migrations.RunPython.noop),
        *[migrations.DeleteModel(name=name) for name in (
            "MeterValue", "OcppTransaction", "Reservation", "Connector",
            "CertificateRecord", "ChargerConnection", "ChargerTimelineProgress",
            "ChargerVariable", "ChargingProfile", "CompatibilityEvidence",
            "InboundProtocolRequest", "MeterReadingBatch", "MonitoringRecord",
            "NotificationRecord", "OperationalStatusRecord", "ProtocolOperation",
            "Charger", "StationModel", "OcppPolicy",
        )],
    ]
