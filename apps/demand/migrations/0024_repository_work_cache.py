import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("demand", "0023_repository_retirement")]
    operations = [
        migrations.CreateModel(
            name="RepositoryWorkCache",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("captured_at", models.DateTimeField(blank=True, null=True)),
                ("membership_digest", models.CharField(default="", max_length=64)),
                ("pulls", models.JSONField(default=list)),
                ("selected_issues", models.JSONField(default=list)),
                ("selected_pulls", models.JSONField(default=list)),
                ("refresh_id", models.UUIDField(blank=True, null=True)),
                ("request_key", models.CharField(default="", max_length=100)),
                ("requested_at", models.DateTimeField(blank=True, null=True)),
                ("owner_epoch", models.PositiveBigIntegerField(blank=True, null=True)),
                ("repository", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,
                                                    to="demand.repository")),
            ],
        ),
    ]
