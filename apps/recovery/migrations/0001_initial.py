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
    initial = True
    dependencies = [
        ("workflows", "0005_live_tokens"), migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(name="Release", fields=[
            ("id", pk()), ("sequence", models.PositiveIntegerField(unique=True)),
            ("snapshot", models.JSONField()), ("digest", models.CharField(max_length=64)),
            ("origin", models.CharField(max_length=24)), ("owner_epoch", models.PositiveBigIntegerField()),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("actor", fk(settings.AUTH_USER_MODEL)), ("workflow", fk("workflows.workflowinstance", null=True)),
            ("previous", fk("recovery.release", null=True)), ("event", one("events.eventenvelope")),
        ]),
        migrations.CreateModel(name="RecoveryState", fields=[
            ("id", models.PositiveSmallIntegerField(default=1, editable=False, primary_key=True, serialize=False)),
            ("version", models.PositiveIntegerField(default=1)), ("mode", models.CharField(default="paused", max_length=16)),
            ("active", fk("recovery.release")),
        ], options={"constraints": [
            models.CheckConstraint(condition=models.Q(id=1), name="recovery_single_state"),
            models.CheckConstraint(condition=models.Q(mode__in=("paused", "enabled", "restored")),
                                   name="recovery_valid_mode"),
        ]}),
        migrations.CreateModel(name="Publication", fields=[
            ("id", pk()), ("command_id", models.UUIDField(unique=True)),
            ("request_digest", models.CharField(max_length=64)), ("snapshot", models.JSONField()),
            ("digest", models.CharField(max_length=64)), ("base_version", models.PositiveIntegerField()),
            ("owner_epoch", models.PositiveBigIntegerField()), ("instance", one("workflows.workflowinstance")),
            ("base", fk("recovery.release")), ("actor", fk(settings.AUTH_USER_MODEL)),
            ("event", one("events.eventenvelope")),
        ]),
    ]
