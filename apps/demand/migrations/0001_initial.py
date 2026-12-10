import django.db.models.deletion
from django.db import migrations, models


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def fk(to, **kwargs):
    return models.ForeignKey(to=to, on_delete=django.db.models.deletion.PROTECT, **kwargs)


class Migration(migrations.Migration):
    initial = True
    dependencies = [("configuration", "0001_initial"), ("governance", "0001_initial")]
    operations = [
        migrations.CreateModel(
            name="Repository",
            fields=[
                ("id", pk()),
                ("provider", models.CharField(default="github-fixture-v1", max_length=32)),
                ("external_id", models.PositiveBigIntegerField()),
                ("name", models.CharField(max_length=200)),
                ("enabled", models.BooleanField(default=True)),
                ("version", models.PositiveIntegerField(default=1)),
                ("poll_generation", models.PositiveIntegerField(default=0)),
                ("status", models.CharField(default="unknown", max_length=16)),
                ("observed_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("provider", "external_id"), name="demand_repository_identity",
            )]},
        ),
        migrations.CreateModel(
            name="Issue",
            fields=[
                ("id", pk()),
                ("provider", models.CharField(max_length=32)),
                ("external_id", models.PositiveBigIntegerField()),
                ("number", models.PositiveBigIntegerField()),
                ("title", models.CharField(max_length=256)),
                ("state", models.CharField(max_length=8)),
                ("remote_updated_at", models.DateTimeField()),
                ("payload_digest", models.CharField(max_length=64)),
                ("conflict", models.BooleanField(default=False)),
                ("observed_at", models.DateTimeField()),
                ("poll_generation", models.PositiveIntegerField(default=0)),
                ("repository", fk("demand.repository")),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("provider", "external_id"), name="demand_issue_identity",
            )]},
        ),
        migrations.CreateModel(
            name="Observation",
            fields=[
                ("id", pk()),
                ("source", models.CharField(max_length=16)),
                ("result", models.CharField(max_length=16)),
                ("payload", models.JSONField()),
                ("payload_digest", models.CharField(max_length=64)),
                ("observed_at", models.DateTimeField(auto_now_add=True)),
                ("issue", fk("demand.issue")),
                ("repository", fk("demand.repository")),
            ],
        ),
        migrations.CreateModel(
            name="WebhookDelivery",
            fields=[
                ("id", pk()),
                ("delivery_id", models.UUIDField(unique=True)),
                ("digest", models.CharField(max_length=64)),
                ("received_at", models.DateTimeField(auto_now_add=True)),
                ("repository", fk("demand.repository")),
                ("observation", fk("demand.observation")),
            ],
        ),
        migrations.CreateModel(
            name="PollReceipt",
            fields=[
                ("id", pk()),
                ("generation", models.PositiveIntegerField()),
                ("status", models.CharField(max_length=16)),
                ("pages", models.PositiveIntegerField()),
                ("observed", models.PositiveIntegerField()),
                ("next_cursor", models.PositiveIntegerField(null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("repository", fk("demand.repository")),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("repository", "generation"), name="demand_poll_generation",
            )]},
        ),
        migrations.CreateModel(
            name="DemandItem",
            fields=[
                ("id", pk()),
                ("kind", models.CharField(max_length=16)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("record", models.OneToOneField(
                    to="configuration.record", on_delete=django.db.models.deletion.PROTECT,
                )),
            ],
        ),
        migrations.CreateModel(
            name="IssueLink",
            fields=[
                ("id", pk()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("demand", fk("demand.demanditem", related_name="issue_links")),
                ("issue", fk("demand.issue")),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("demand", "issue"), name="demand_issue_link_unique",
            )]},
        ),
    ]
