import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def primary_key():
    return models.BigAutoField(
        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
    )


def user_field(**kwargs):
    return models.ForeignKey(
        on_delete=django.db.models.deletion.PROTECT,
        related_name="+", to=settings.AUTH_USER_MODEL, **kwargs
    )


class Migration(migrations.Migration):
    initial = True
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("nodes", "0002_initial"),
    ]
    operations = [
        migrations.CreateModel(
            name="Definition",
            fields=[
                ("id", primary_key()),
                ("key", models.SlugField(max_length=80, unique=True)),
                ("draft", models.JSONField()),
                ("version", models.PositiveIntegerField(default=1)),
                ("latest_revision", models.PositiveIntegerField(default=0)),
                ("reviewed_digest", models.CharField(blank=True, max_length=64)),
                ("reviewed_by", user_field(blank=True, null=True)),
                ("updated_by", user_field()),
            ],
            options={"permissions": [
                ("review_definition", "Can review configuration definition"),
                ("publish_definition", "Can publish configuration definition"),
            ]},
        ),
        migrations.CreateModel(
            name="Revision",
            fields=[
                ("id", primary_key()),
                ("number", models.PositiveIntegerField()),
                ("document", models.JSONField()),
                ("digest", models.CharField(max_length=64)),
                ("published_at", models.DateTimeField(auto_now_add=True)),
                ("definition", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="revisions", to="configuration.definition",
                )),
                ("reviewed_by", user_field()),
                ("published_by", user_field()),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("definition", "number"), name="configuration_revision_unique"
            )]},
        ),
        migrations.CreateModel(
            name="RevisionDependency",
            fields=[
                ("id", primary_key()),
                ("field_id", models.SlugField(max_length=80)),
                ("revision", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="dependencies", to="configuration.revision",
                )),
                ("target", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="+", to="configuration.revision",
                )),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("revision", "field_id"), name="configuration_dependency_unique"
            )]},
        ),
        migrations.CreateModel(
            name="Record",
            fields=[
                ("id", primary_key()),
                ("version", models.PositiveIntegerField(default=1)),
                ("values", models.JSONField(default=dict)),
                ("definition", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    to="configuration.definition",
                )),
                ("revision", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    to="configuration.revision",
                )),
                ("native_node", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                    to="nodes.node",
                )),
                ("updated_by", user_field()),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("definition", "native_node"),
                name="configuration_native_extension_unique",
            )]},
        ),
        migrations.CreateModel(
            name="RecordLink",
            fields=[
                ("id", primary_key()),
                ("field_id", models.SlugField(max_length=80)),
                ("record", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="links", to="configuration.record",
                )),
                ("target", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="+", to="configuration.record",
                )),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("record", "field_id"), name="configuration_record_link_unique"
            )]},
        ),
    ]
