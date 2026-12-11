import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def fk(to, **kwargs):
    return models.ForeignKey(to=to, on_delete=django.db.models.deletion.PROTECT, **kwargs)


class Migration(migrations.Migration):
    dependencies = [
        ("demand", "0003_changes"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="Product",
            fields=[
                ("id", pk()), ("key", models.SlugField(max_length=80, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name="ProductRevision",
            fields=[
                ("id", pk()), ("product", fk("demand.product", related_name="revisions")),
                ("number", models.PositiveIntegerField()),
                ("name", models.CharField(max_length=160)),
                ("lifecycle", models.CharField(max_length=16)),
                ("metadata", models.JSONField(default=dict)),
                ("command_id", models.UUIDField(unique=True)),
                ("digest", models.CharField(max_length=64)),
                ("actor", fk(settings.AUTH_USER_MODEL)),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=("product", "number"), name="demand_product_revision_unique"),
                models.CheckConstraint(condition=models.Q(lifecycle__in=("planned", "active", "maintenance", "retired")),
                                       name="demand_product_lifecycle"),
            ]},
        ),
        migrations.CreateModel(
            name="ProductComponent",
            fields=[
                ("id", pk()), ("revision", fk("demand.productrevision", related_name="components")),
                ("key", models.SlugField(max_length=80)),
                ("repository", fk("demand.repository")),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("revision", "key"), name="demand_product_component_unique",
            )]},
        ),
    ]
