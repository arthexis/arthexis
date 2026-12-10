import django.db.models.deletion
from django.db import migrations, models


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


class Migration(migrations.Migration):
    dependencies = [("workflows", "0002_execution")]
    operations = [
        migrations.CreateModel(name="DispatchFixtureGate", fields=[
            ("id", models.PositiveSmallIntegerField(default=1, editable=False, primary_key=True, serialize=False)),
            ("serial", models.PositiveBigIntegerField(default=0)),
        ]),
        migrations.CreateModel(name="DispatchFixtureJob", fields=[
            ("id", pk()), ("invocation_id", models.UUIDField(unique=True)),
            ("identity_digest", models.CharField(max_length=64)), ("intent_digest", models.CharField(max_length=64)),
            ("provider", models.CharField(max_length=80)), ("destination", models.CharField(max_length=80)),
            ("mode", models.CharField(max_length=32)), ("fence", models.PositiveIntegerField()),
            ("admitted", models.BooleanField()), ("created_at", models.DateTimeField(auto_now_add=True)),
        ], options={"constraints": [models.UniqueConstraint(
            fields=("identity_digest",), condition=models.Q(admitted=True),
            name="workflows_fixture_dispatch_identity",
        )]}),
        migrations.CreateModel(name="DispatchFixtureReceipt", fields=[
            ("id", pk()), ("sequence", models.PositiveIntegerField()),
            ("state", models.CharField(max_length=16)), ("reason", models.CharField(max_length=48)),
            ("heartbeat", models.BooleanField(default=False)), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("job", models.ForeignKey(to="workflows.dispatchfixturejob", on_delete=django.db.models.deletion.PROTECT, related_name="receipts")),
        ], options={"constraints": [models.UniqueConstraint(
            fields=("job", "sequence"), name="workflows_fixture_dispatch_sequence",
        )]}),
    ]
