from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("demand", "0015_portfolio_work_estimate")]
    operations = [
        migrations.AddField(model_name="portfoliosnapshot", name="workspace_evidence",
                            field=models.JSONField(default=dict)),
    ]
