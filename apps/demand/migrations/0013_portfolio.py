import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def fk(to, **kwargs):
    return models.ForeignKey(to=to, on_delete=django.db.models.deletion.PROTECT, **kwargs)


def receipt():
    return [
        ("command_id", models.UUIDField(unique=True)),
        ("request_digest", models.CharField(max_length=64)),
        ("actor", fk(settings.AUTH_USER_MODEL)),
        ("owner_epoch", models.PositiveBigIntegerField()),
        ("created_at", models.DateTimeField(auto_now_add=True)),
    ]


class Migration(migrations.Migration):
    dependencies = [
        ("demand", "0012_dependency_work"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="PortfolioPolicy",
            fields=[("id", pk()), ("number", models.PositiveIntegerField(unique=True)),
                    ("document", models.JSONField()), ("digest", models.CharField(max_length=64)), *receipt()],
        ),
        migrations.CreateModel(
            name="PortfolioSnapshot",
            fields=[("id", pk()), ("number", models.PositiveIntegerField(unique=True)),
                    ("graph", fk("demand.dependencysnapshot")), ("policy", fk("demand.portfoliopolicy")),
                    ("digest", models.CharField(max_length=64)),
                    ("repository_count", models.PositiveIntegerField()),
                    ("investment_count", models.PositiveIntegerField()), *receipt()],
        ),
        migrations.CreateModel(
            name="PortfolioPartition",
            fields=[("id", pk()), ("snapshot", fk("demand.portfoliosnapshot", related_name="partitions")),
                    ("repository", fk("demand.repository")), ("document", models.JSONField()),
                    ("digest", models.CharField(max_length=64))],
            options={"constraints": [models.UniqueConstraint(
                fields=("snapshot", "repository"), name="demand_portfolio_partition_unique",
            )]},
        ),
        migrations.CreateModel(
            name="PortfolioAssessment",
            fields=[("id", pk()), ("snapshot", fk("demand.portfoliosnapshot", related_name="assessments")),
                    ("revision", fk("demand.strategicrevision")), ("document", models.JSONField()),
                    ("digest", models.CharField(max_length=64))],
            options={"constraints": [models.UniqueConstraint(
                fields=("snapshot", "revision"), name="demand_portfolio_assessment_unique",
            )]},
        ),
    ]
