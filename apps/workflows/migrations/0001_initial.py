import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def user(**kwargs):
    return models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT, **kwargs)


def fk(to, **kwargs):
    return models.ForeignKey(to=to, on_delete=django.db.models.deletion.PROTECT, **kwargs)


class Migration(migrations.Migration):
    initial = True
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("configuration", "0001_initial"),
        ("events", "0003_event_outbox"),
        ("governance", "0001_initial"),
    ]
    operations = [
        migrations.CreateModel(
            name="WorkflowDefinition",
            fields=[
                ("id", pk()),
                ("key", models.SlugField(max_length=80, unique=True)),
                ("draft", models.JSONField()),
                ("version", models.PositiveIntegerField(default=1)),
                ("latest_revision", models.PositiveIntegerField(default=0)),
                ("reviewed_digest", models.CharField(blank=True, max_length=64)),
                ("reviewed_epoch", models.PositiveBigIntegerField(blank=True, null=True)),
                ("reviewed_by", user(blank=True, null=True, related_name="+")),
            ],
        ),
        migrations.CreateModel(
            name="WorkflowRevision",
            fields=[
                ("id", pk()),
                ("number", models.PositiveIntegerField()),
                ("graph", models.JSONField()),
                ("digest", models.CharField(max_length=64)),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("definition", fk("workflows.workflowdefinition")),
                ("subject_revision", fk("configuration.revision")),
                ("reviewed_by", user(related_name="+")),
                ("published_by", user(related_name="+")),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("definition", "number"), name="workflows_revision_unique",
            )]},
        ),
        migrations.CreateModel(
            name="WorkflowInstance",
            fields=[
                ("id", pk()),
                ("step", models.SlugField(max_length=80)),
                ("status", models.CharField(max_length=16)),
                ("version", models.PositiveIntegerField(default=1)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("revision", fk("workflows.workflowrevision")),
                ("subject", fk("configuration.record")),
            ],
        ),
        migrations.CreateModel(
            name="Transition",
            fields=[
                ("id", pk()),
                ("sequence", models.PositiveIntegerField()),
                ("command_id", models.UUIDField(unique=True)),
                ("request_digest", models.CharField(max_length=64)),
                ("approval_digest", models.CharField(blank=True, max_length=64)),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("subject_version", models.PositiveIntegerField()),
                ("source_step", models.SlugField(blank=True, max_length=80)),
                ("target_step", models.SlugField(max_length=80)),
                ("outcome", models.SlugField(max_length=80)),
                ("status", models.CharField(max_length=16)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("instance", fk("workflows.workflowinstance", related_name="transitions")),
                ("revision", fk("workflows.workflowrevision")),
                ("actor", user()),
                ("event", models.OneToOneField(
                    to="events.eventenvelope", on_delete=django.db.models.deletion.PROTECT,
                )),
            ],
            options={"ordering": ("sequence",), "constraints": [models.UniqueConstraint(
                fields=("instance", "sequence"), name="workflows_transition_unique",
            )]},
        ),
    ]
