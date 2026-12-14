from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("demand", "0021_drive_checkpoints")]

    operations = [
        migrations.AddField(
            model_name="productcomponent", name="role",
            field=models.CharField(max_length=16, blank=True, default=""),
        ),
        migrations.AddField(
            model_name="productcomponent", name="purpose",
            field=models.CharField(max_length=240, blank=True, default=""),
        ),
    ]
