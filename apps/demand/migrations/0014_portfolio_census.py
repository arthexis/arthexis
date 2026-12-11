import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("demand", "0013_portfolio"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="PortfolioCensusPage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("census_id", models.UUIDField()),
                ("snapshot", models.ForeignKey(to="demand.portfoliosnapshot", on_delete=django.db.models.deletion.PROTECT)),
                ("number", models.PositiveIntegerField()),
                ("expected_total", models.PositiveIntegerField()),
                ("final", models.BooleanField()),
                ("previous_digest", models.CharField(max_length=64)),
                ("entries", models.JSONField()),
                ("digest", models.CharField(max_length=64)),
                ("command_id", models.UUIDField(unique=True)),
                ("actor", models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT)),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("census_id", "number"), name="demand_portfolio_census_page_unique",
            )]},
        ),
    ]
