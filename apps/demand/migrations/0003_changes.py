import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def fk(to, **kwargs):
    return models.ForeignKey(to=to, on_delete=django.db.models.deletion.PROTECT, **kwargs)


def one(to):
    return models.OneToOneField(to=to, on_delete=django.db.models.deletion.PROTECT)


class Migration(migrations.Migration):
    dependencies = [("demand", "0002_workspace"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="PullRequest", fields=[
            ("id", pk()), ("external_id", models.PositiveBigIntegerField(unique=True)),
            ("number", models.PositiveBigIntegerField()), ("conflict", models.BooleanField(default=False)),
            ("repository", fk("demand.repository")),
        ], options={"constraints": [models.UniqueConstraint(fields=("repository", "number"), name="demand_pull_number_unique")]}),
        migrations.CreateModel(name="PullObservation", fields=[
            ("id", pk()), ("delivery_id", models.UUIDField(unique=True)), ("payload", models.JSONField()),
            ("digest", models.CharField(max_length=64)), ("source_time", models.DateTimeField()),
            ("received_at", models.DateTimeField(auto_now_add=True)), ("result", models.CharField(max_length=16)),
            ("pull", fk("demand.pullrequest")),
        ]),
        migrations.AddField(model_name="pullrequest", name="latest",
                            field=fk("demand.pullobservation", null=True, related_name="+")),
        migrations.CreateModel(name="Package", fields=[
            ("id", pk()), ("version", models.PositiveIntegerField(default=1)),
            ("demand", fk("demand.demanditem")), ("record", one("configuration.record")),
        ]),
        migrations.CreateModel(name="PackageLine", fields=[
            ("id", pk()), ("package", fk("demand.package", related_name="lines")),
            ("record", one("configuration.record")),
        ]),
        migrations.CreateModel(name="PackagePull", fields=[
            ("id", pk()), ("line", fk("demand.packageline", related_name="pull_links")),
            ("pull", fk("demand.pullrequest")),
        ], options={"constraints": [models.UniqueConstraint(fields=("line", "pull"), name="demand_package_pull_unique")]}),
        migrations.CreateModel(name="PackageDecision", fields=[
            ("id", pk()), ("sequence", models.PositiveIntegerField()),
            ("kind", models.CharField(max_length=16)), ("owner_epoch", models.PositiveBigIntegerField()),
            ("evidence", models.JSONField()), ("evidence_digest", models.CharField(max_length=64)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("package", fk("demand.package", related_name="decisions")),
            ("actor", fk(settings.AUTH_USER_MODEL)), ("event", one("events.eventenvelope")),
        ], options={"constraints": [models.UniqueConstraint(fields=("package", "sequence"), name="demand_package_decision_unique")]}),
    ]
