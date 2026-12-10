import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("recovery", "0001_initial"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="GenerationImport", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("source_digest", models.CharField(max_length=64, unique=True)),
            ("plan_digest", models.CharField(max_length=64)), ("mapping", models.CharField(max_length=80)),
            ("report", models.JSONField()), ("report_digest", models.CharField(max_length=64)),
            ("owner_epoch", models.PositiveBigIntegerField()), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("release", models.ForeignKey(to="recovery.release", on_delete=django.db.models.deletion.PROTECT)),
            ("actor", models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT)),
            ("event", models.OneToOneField(to="events.eventenvelope", on_delete=django.db.models.deletion.PROTECT)),
        ]),
        migrations.CreateModel(name="HistoricalReference", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("kind", models.CharField(max_length=24)), ("source_id", models.PositiveBigIntegerField()),
            ("document", models.JSONField()), ("digest", models.CharField(max_length=64)),
            ("migration", models.ForeignKey(to="recovery.generationimport", related_name="references",
                                           on_delete=django.db.models.deletion.PROTECT)),
        ], options={"constraints": [models.UniqueConstraint(fields=("migration", "kind", "source_id"),
                                                            name="generation_reference_unique")]}),
    ]
