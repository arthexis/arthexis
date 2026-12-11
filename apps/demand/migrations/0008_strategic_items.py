import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def fk(to, **kwargs):
    return models.ForeignKey(to=to, on_delete=django.db.models.deletion.PROTECT, **kwargs)


class Migration(migrations.Migration):
    dependencies = [
        ("demand", "0007_product_approval"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="StrategicItem",
            fields=[
                ("id", pk()), ("key", models.SlugField(max_length=80, unique=True)),
                ("kind", models.CharField(max_length=16)),
                ("parent", fk("demand.strategicitem", null=True, blank=True, related_name="children")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"constraints": [models.CheckConstraint(
                condition=models.Q(kind__in=("initiative", "investment", "feature", "story")),
                name="demand_strategic_item_kind",
            )]},
        ),
        migrations.CreateModel(
            name="StrategicRevision",
            fields=[
                ("id", pk()), ("item", fk("demand.strategicitem", related_name="revisions")),
                ("number", models.PositiveIntegerField()),
                ("title", models.CharField(max_length=160)), ("outcome", models.TextField()),
                ("criteria", models.JSONField(default=list)), ("constraints", models.JSONField(default=list)),
                ("lifecycle", models.CharField(max_length=16)),
                ("command_id", models.UUIDField(unique=True)),
                ("digest", models.CharField(max_length=64)),
                ("actor", fk(settings.AUTH_USER_MODEL)),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=("item", "number"), name="demand_strategic_revision_unique"),
                models.CheckConstraint(condition=models.Q(lifecycle__in=("planned", "in_progress", "archived")),
                                       name="demand_strategic_revision_lifecycle"),
            ]},
        ),
        migrations.CreateModel(
            name="StrategicProductLink",
            fields=[
                ("id", pk()), ("revision", fk("demand.strategicrevision", related_name="product_links")),
                ("product_revision", fk("demand.productrevision")),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("revision", "product_revision"), name="demand_strategic_product_link_unique",
            )]},
        ),
    ]
