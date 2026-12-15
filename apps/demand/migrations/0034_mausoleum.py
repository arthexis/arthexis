from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("demand", "0033_repository_runtime"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="MausoleumEpitaph",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("key", models.SlugField(max_length=80)),
                ("number", models.PositiveIntegerField()),
                ("document", models.JSONField()),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
            options={"constraints": [models.UniqueConstraint(fields=("owner_epoch", "key", "number"), name="demand_mausoleum_epitaph_revision")]},
        ),
        migrations.CreateModel(
            name="MausoleumProposal",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("number", models.PositiveIntegerField()),
                ("labels", models.JSONField()),
                ("context", models.CharField(blank=True, max_length=1000)),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
                ("story", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="demand.strategicrevision")),
            ],
            options={"constraints": [models.UniqueConstraint(fields=("owner_epoch", "story", "number"), name="demand_mausoleum_proposal_revision")]},
        ),
        migrations.CreateModel(
            name="MausoleumDisposition",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("token", models.CharField(max_length=64)),
                ("disposition", models.CharField(max_length=16)),
                ("reason", models.CharField(blank=True, max_length=500)),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
                ("story", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="demand.strategicitem")),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=("owner_epoch", "story", "token"), name="demand_mausoleum_disposition_identity"),
                models.CheckConstraint(condition=models.Q(disposition__in=("dismissed", "revisit")), name="demand_mausoleum_disposition_kind"),
            ]},
        ),
    ]
