import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def fk(to, **kwargs):
    return models.ForeignKey(to=to, on_delete=django.db.models.deletion.PROTECT, **kwargs)


class Migration(migrations.Migration):
    dependencies = [
        ("demand", "0010_strategic_evidence"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="DependencySnapshot",
            fields=[
                ("id", pk()), ("number", models.PositiveIntegerField(unique=True)),
                ("command_id", models.UUIDField(unique=True)),
                ("request_digest", models.CharField(max_length=64)), ("digest", models.CharField(max_length=64)),
                ("node_count", models.PositiveIntegerField()), ("edge_count", models.PositiveIntegerField()),
                ("actor", fk(settings.AUTH_USER_MODEL)), ("owner_epoch", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name="DependencyNode",
            fields=[
                ("id", pk()), ("snapshot", fk("demand.dependencysnapshot", related_name="nodes")),
                ("key", models.CharField(max_length=100)), ("kind", models.CharField(max_length=16)),
                ("repository", fk("demand.repository", null=True)),
                ("component", fk("demand.productcomponent", null=True)),
                ("strategic_revision", fk("demand.strategicrevision", null=True)),
                ("observation", models.JSONField()), ("digest", models.CharField(max_length=64)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=("snapshot", "key"), name="demand_graph_node_unique"),
                models.CheckConstraint(condition=(
                    models.Q(kind="repository", repository__isnull=False, component__isnull=True, strategic_revision__isnull=True)
                    | models.Q(kind="component", repository__isnull=True, component__isnull=False, strategic_revision__isnull=True)
                    | models.Q(kind="strategy", repository__isnull=True, component__isnull=True, strategic_revision__isnull=False)
                ), name="demand_graph_node_identity"),
            ]},
        ),
        migrations.CreateModel(
            name="DependencyEdge",
            fields=[
                ("id", pk()), ("snapshot", fk("demand.dependencysnapshot", related_name="edges")),
                ("consumer", fk("demand.dependencynode", related_name="dependencies")),
                ("supplier", fk("demand.dependencynode", related_name="dependents")),
                ("kind", models.CharField(max_length=24)), ("evidence", models.JSONField()),
                ("digest", models.CharField(max_length=64)),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("snapshot", "consumer", "supplier", "kind", "digest"), name="demand_graph_edge_unique",
            )]},
        ),
    ]
