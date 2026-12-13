import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def fk(to, **kwargs):
    return models.ForeignKey(to=to, on_delete=django.db.models.deletion.PROTECT, **kwargs)


class Migration(migrations.Migration):
    dependencies = [
        ("workflows", "0005_live_tokens"),
        ("demand", "0018_inventory_import"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(name="ExternalExecution", fields=[
            ("id", pk()),
            ("occurrence", fk("workflows.transition", related_name="external_executions")),
            ("repository", fk("demand.repository")),
            ("provider", models.CharField(max_length=32)),
            ("node", models.CharField(max_length=80)),
            ("task_id", models.CharField(max_length=128)),
            ("actor", fk(settings.AUTH_USER_MODEL)),
            ("owner_epoch", models.PositiveBigIntegerField()),
            ("created_at", models.DateTimeField(auto_now_add=True)),
        ], options={"constraints": [models.UniqueConstraint(
            fields=("provider", "node", "task_id"), name="workflows_external_task_identity",
        )]}),
        migrations.CreateModel(name="ExecutionObservation", fields=[
            ("id", pk()),
            ("execution", fk("workflows.externalexecution", related_name="observations")),
            ("sequence", models.PositiveIntegerField()),
            ("document", models.JSONField()),
            ("digest", models.CharField(max_length=64)),
            ("actor", fk(settings.AUTH_USER_MODEL)),
            ("owner_epoch", models.PositiveBigIntegerField()),
            ("received_at", models.DateTimeField(auto_now_add=True)),
        ], options={"constraints": [
            models.UniqueConstraint(fields=("execution", "sequence"), name="workflows_external_obs_sequence"),
            models.UniqueConstraint(fields=("execution", "digest"), name="workflows_external_obs_digest"),
        ]}),
    ]
