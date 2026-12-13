from django.db import migrations


def require_empty_credentials(apps, schema_editor):
    alias = schema_editor.connection.alias
    for name in ("CardCredential", "AuthorizationAttempt"):
        if apps.get_model("cards", name).objects.using(alias).exists():
            raise RuntimeError("Technical card history requires verified external custody before retirement.")
    if apps.get_model("energy", "CustomerAccount").objects.using(alias).exclude(ocpp_id_tag="").exists():
        raise RuntimeError("Account credential history requires verified external custody before retirement.")


class Migration(migrations.Migration):
    dependencies = [
        ("cards", "0004_cardcredential_auto_learned"),
        ("energy", "0003_customeraccount_ocpp_id_tag"),
    ]
    operations = [
        migrations.RunPython(require_empty_credentials, migrations.RunPython.noop),
        migrations.DeleteModel(name="AuthorizationAttempt"),
        migrations.DeleteModel(name="CardCredential"),
    ]
