import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("demand", "0014_portfolio_census"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="PortfolioWorkEstimate",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("snapshot", models.ForeignKey(to="demand.portfoliosnapshot", related_name="work_estimates", on_delete=django.db.models.deletion.PROTECT)),
                ("work", models.ForeignKey(to="demand.dependencywork", on_delete=django.db.models.deletion.PROTECT)),
                ("number", models.PositiveIntegerField()),
                ("document", models.JSONField()),
                ("digest", models.CharField(max_length=64)),
                ("command_id", models.UUIDField(unique=True)),
                ("actor", models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT)),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("snapshot", "work", "number"), name="demand_portfolio_work_estimate_unique",
            )]},
        ),
    ]
