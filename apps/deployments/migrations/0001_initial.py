import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def fk(to):
    return models.ForeignKey(to=to, on_delete=django.db.models.deletion.PROTECT)


def one(to):
    return models.OneToOneField(to=to, on_delete=django.db.models.deletion.PROTECT)


class Migration(migrations.Migration):
    initial = True
    dependencies = [("demand", "0003_changes"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="FixtureObservation", fields=[
            ("id", pk()), ("delivery_id", models.UUIDField(unique=True)),
            ("kind", models.CharField(max_length=16)), ("catalog", models.CharField(max_length=80)),
            ("catalog_digest", models.CharField(max_length=64)),
            ("target", models.CharField(blank=True, max_length=80)), ("payload", models.JSONField()),
            ("digest", models.CharField(max_length=64)), ("observed_at", models.DateTimeField()),
            ("received_at", models.DateTimeField(auto_now_add=True)),
        ], options={"indexes": [models.Index(fields=("kind", "catalog", "target", "-observed_at"),
                                            name="deploy_fixture_stream_idx")]}),
        migrations.CreateModel(name="DeploymentPlan", fields=[
            ("id", pk()), ("command_id", models.UUIDField(unique=True)),
            ("document", models.JSONField()), ("digest", models.CharField(max_length=64)),
            ("owner_epoch", models.PositiveBigIntegerField()), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("package", fk("demand.package")), ("actor", fk(settings.AUTH_USER_MODEL)),
            ("event", one("events.eventenvelope")),
        ]),
        migrations.CreateModel(name="PlanApproval", fields=[
            ("id", pk()), ("digest", models.CharField(max_length=64)),
            ("owner_epoch", models.PositiveBigIntegerField()), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("plan", one("deployments.deploymentplan")), ("actor", fk(settings.AUTH_USER_MODEL)),
            ("event", one("events.eventenvelope")),
        ]),
    ]
