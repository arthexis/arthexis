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
    dependencies = [
        ("demand", "0001_initial"), ("workflows", "0002_execution"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="WorkspacePolicy",
            fields=[
                ("id", models.PositiveSmallIntegerField(default=1, editable=False, primary_key=True, serialize=False)),
                ("limit", models.PositiveSmallIntegerField(default=3)),
                ("version", models.PositiveIntegerField(default=1)),
            ],
            options={"constraints": [
                models.CheckConstraint(condition=models.Q(id=1), name="demand_workspace_singleton"),
                models.CheckConstraint(condition=models.Q(limit__gte=1, limit__lte=100), name="demand_workspace_limit"),
            ]},
        ),
        migrations.CreateModel(
            name="WorkspaceEntry",
            fields=[
                ("id", pk()), ("created_at", models.DateTimeField(auto_now_add=True)),
                ("demand", one("demand.demanditem")), ("workflow", one("workflows.workflowinstance")),
            ],
        ),
        migrations.CreateModel(
            name="Dependency",
            fields=[
                ("id", pk()), ("active", models.BooleanField(default=True)),
                ("demand", fk("demand.demanditem", related_name="prerequisites")),
                ("prerequisite", fk("demand.demanditem", related_name="dependents")),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=("demand", "prerequisite"), name="demand_dependency_unique"),
                models.CheckConstraint(condition=~models.Q(demand=models.F("prerequisite")),
                                       name="demand_dependency_not_self"),
            ]},
        ),
        migrations.CreateModel(
            name="Reservation",
            fields=[
                ("id", pk()), ("command_id", models.UUIDField(unique=True)),
                ("request_digest", models.CharField(max_length=64)),
                ("override_reason", models.CharField(blank=True, max_length=240)),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("released_at", models.DateTimeField(blank=True, null=True)),
                ("demand", fk("demand.demanditem")),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("demand",), condition=models.Q(released_at__isnull=True),
                name="demand_one_active_reservation",
            )]},
        ),
        migrations.CreateModel(
            name="WorkspaceEvent",
            fields=[
                ("id", pk()), ("sequence", models.PositiveIntegerField(unique=True)),
                ("operation", models.CharField(max_length=48)),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("evidence", models.JSONField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", fk(settings.AUTH_USER_MODEL)), ("event", one("events.eventenvelope")),
            ],
        ),
    ]
