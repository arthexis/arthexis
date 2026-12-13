from django.db import migrations


def require_empty_tags(apps, schema_editor):
    alias = schema_editor.connection.alias
    if apps.get_model("energy", "CustomerAccount").objects.using(alias).exclude(ocpp_id_tag="").exists():
        raise RuntimeError("Account credential history requires verified external custody before retirement.")


class Migration(migrations.Migration):
    dependencies = [
        ("energy", "0003_customeraccount_ocpp_id_tag"),
        ("cards", "0005_retire_credentials"),
    ]
    operations = [
        migrations.RunPython(require_empty_tags, migrations.RunPython.noop),
        migrations.RemoveField(model_name="customeraccount", name="ocpp_id_tag"),
    ]
