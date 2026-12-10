import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def fk(to, **kwargs):
    return models.ForeignKey(to=to, on_delete=django.db.models.deletion.PROTECT, **kwargs)


class Migration(migrations.Migration):
    dependencies = [("workflows", "0003_dispatch_fixtures"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="WorkflowRevisionDependency", fields=[
            ("id", pk()), ("parent", fk("workflows.workflowrevision", related_name="child_pins")),
            ("child", fk("workflows.workflowrevision", related_name="parent_pins")),
        ], options={"constraints": [models.UniqueConstraint(fields=("parent", "child"), name="workflow_child_pin_unique")]}),
        migrations.CreateModel(name="DesignerLayout", fields=[
            ("id", pk()), ("definition", fk("workflows.workflowdefinition")),
            ("graph_digest", models.CharField(max_length=64)),
            ("version", models.PositiveIntegerField(default=1)),
            ("coordinates", models.JSONField()),
        ], options={"constraints": [models.UniqueConstraint(fields=("definition", "graph_digest"), name="workflow_layout_unique")]}),
        migrations.CreateModel(name="SimulationReceipt", fields=[
            ("id", pk()), ("revision", fk("workflows.workflowrevision")),
            ("subject", fk("configuration.record")), ("subject_version", models.PositiveIntegerField()),
            ("command_id", models.UUIDField(unique=True)), ("request_digest", models.CharField(max_length=64)),
            ("result", models.JSONField()), ("result_digest", models.CharField(max_length=64)),
            ("actor", fk(settings.AUTH_USER_MODEL)), ("owner_epoch", models.PositiveBigIntegerField()),
            ("event", models.OneToOneField(to="events.eventenvelope", on_delete=django.db.models.deletion.PROTECT)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
        ]),
    ]
