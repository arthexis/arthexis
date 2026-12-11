import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("demand", "0005_product_releases"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="ReleaseSupportRevision",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("release", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                              related_name="support_revisions", to="demand.productrelease")),
                ("number", models.PositiveIntegerField()),
                ("status", models.CharField(max_length=16)),
                ("reason", models.CharField(max_length=240)),
                ("command_id", models.UUIDField(unique=True)),
                ("digest", models.CharField(max_length=64)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=("release", "number"), name="demand_release_support_unique"),
                models.CheckConstraint(condition=models.Q(status__in=("supported", "maintenance", "unsupported")),
                                       name="demand_release_support_status"),
            ]},
        ),
    ]
