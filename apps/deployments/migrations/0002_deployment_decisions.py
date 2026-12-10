import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("deployments", "0001_initial"), ("workflows", "0003_dispatch_fixtures"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(name="DeploymentDecision", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("kind", models.CharField(max_length=24)), ("evidence", models.JSONField()),
            ("digest", models.CharField(max_length=64)), ("owner_epoch", models.PositiveBigIntegerField()),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("execution", models.ForeignKey(to="workflows.execution", on_delete=django.db.models.deletion.PROTECT)),
            ("plan", models.ForeignKey(to="deployments.deploymentplan", on_delete=django.db.models.deletion.PROTECT)),
            ("actor", models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT)),
            ("event", models.OneToOneField(to="events.eventenvelope", on_delete=django.db.models.deletion.PROTECT)),
        ], options={"constraints": [models.UniqueConstraint(
            fields=("execution", "kind", "digest"), name="deployment_decision_unique",
        )]}),
    ]
