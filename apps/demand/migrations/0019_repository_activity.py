import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("demand", "0018_inventory_import"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(name="RepositoryActivity", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("repository", models.ForeignKey(to="demand.repository", on_delete=django.db.models.deletion.PROTECT)),
            ("captured_at", models.DateTimeField()),
            ("document", models.JSONField()),
            ("digest", models.CharField(max_length=64, unique=True)),
            ("actor", models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT)),
            ("owner_epoch", models.PositiveBigIntegerField()),
        ], options={
            "indexes": [models.Index(fields=["repository", "-captured_at"], name="demand_repo_activity_time")],
            "constraints": [models.UniqueConstraint(fields=("repository", "captured_at"), name="demand_repo_activity_snapshot")],
        }),
    ]
