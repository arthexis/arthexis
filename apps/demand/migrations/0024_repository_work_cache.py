import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("demand", "0023_repository_retirement")]
    operations = [
        migrations.CreateModel(
            name="RepositoryWorkCache",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("captured_at", models.DateTimeField()),
                ("membership_digest", models.CharField(max_length=64)),
                ("open_pulls", models.JSONField(default=list)),
                ("repository", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,
                                                    to="demand.repository")),
            ],
        ),
    ]
