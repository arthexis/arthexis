import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("workflows", "0006_external_observation"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(name="FailureRecovery", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("failure", models.OneToOneField(to="workflows.executionobservation",
                on_delete=django.db.models.deletion.PROTECT, related_name="recovery")),
            ("actor", models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT)),
            ("owner_epoch", models.PositiveBigIntegerField()),
            ("correction", models.CharField(max_length=32)),
            ("reference", models.CharField(max_length=160, blank=True)),
            ("approval_digest", models.CharField(max_length=64)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.AddField(model_name="externalexecution", name="retry_of",
            field=models.OneToOneField(to="workflows.failurerecovery", null=True, blank=True,
                on_delete=django.db.models.deletion.PROTECT, related_name="replacement")),
    ]
