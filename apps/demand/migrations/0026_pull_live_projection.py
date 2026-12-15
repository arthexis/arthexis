from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("demand", "0025_github_webhook_hints")]

    operations = [
        migrations.AddField(
            model_name="pullrequest", name="live_projection", field=models.JSONField(default=dict),
        ),
        migrations.AddField(
            model_name="pullrequest", name="live_observed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
