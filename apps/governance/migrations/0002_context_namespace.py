import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("governance", "0001_initial")]
    operations = [
        migrations.AddField(
            model_name="ownerstate", name="context_namespace",
            field=models.UUIDField(default=uuid.uuid4, editable=False),
        ),
    ]
