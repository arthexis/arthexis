import uuid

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
    dependencies = [("workflows", "0001_initial")]
    operations = [
        migrations.CreateModel(
            name="ActionIntent",
            fields=[
                ("id", pk()),
                ("workflow_version", models.PositiveIntegerField()),
                ("subject_version", models.PositiveIntegerField()),
                ("action", models.CharField(max_length=80)),
                ("action_version", models.PositiveIntegerField()),
                ("effect", models.CharField(max_length=16)),
                ("provider", models.CharField(max_length=80)),
                ("invocation_id", models.UUIDField(default=uuid.uuid4, unique=True)),
                ("command_id", models.UUIDField(unique=True)),
                ("inputs", models.JSONField()),
                ("approval_digest", models.CharField(max_length=64)),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("instance", fk("workflows.workflowinstance")),
                ("actor", fk(settings.AUTH_USER_MODEL)),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("instance", "workflow_version"), name="workflows_action_occurrence_unique",
            )]},
        ),
        migrations.CreateModel(
            name="Execution",
            fields=[
                ("id", pk()),
                ("state", models.CharField(default="queued", max_length=16)),
                ("version", models.PositiveIntegerField(default=1)),
                ("fence", models.PositiveIntegerField(default=0)),
                ("lease_until", models.DateTimeField(blank=True, null=True)),
                ("intent", one("workflows.actionintent")),
            ],
        ),
        migrations.CreateModel(
            name="ExecutionEvent",
            fields=[
                ("id", pk()),
                ("sequence", models.PositiveIntegerField()),
                ("state", models.CharField(max_length=16)),
                ("fence", models.PositiveIntegerField()),
                ("reason", models.CharField(max_length=80)),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("evidence", models.JSONField(default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("execution", fk("workflows.execution", related_name="history")),
                ("actor", fk(settings.AUTH_USER_MODEL)),
                ("event", one("events.eventenvelope")),
            ],
            options={"ordering": ("sequence",), "constraints": [models.UniqueConstraint(
                fields=("execution", "sequence"), name="workflows_execution_sequence_unique",
            )]},
        ),
        migrations.CreateModel(
            name="FixtureReceipt",
            fields=[
                ("id", pk()),
                ("invocation_id", models.UUIDField(unique=True)),
                ("provider", models.CharField(max_length=80)),
                ("approval_digest", models.CharField(max_length=64)),
                ("action", models.CharField(max_length=80)),
                ("action_version", models.PositiveIntegerField()),
                ("fence", models.PositiveIntegerField()),
                ("status", models.CharField(max_length=16)),
                ("result", models.JSONField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
    ]
