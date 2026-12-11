import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def fk(to, **kwargs):
    return models.ForeignKey(to=to, on_delete=django.db.models.deletion.PROTECT, **kwargs)


def receipt_fields():
    return [
        ("command_id", models.UUIDField(unique=True)),
        ("digest", models.CharField(max_length=64)),
        ("actor", fk(settings.AUTH_USER_MODEL)),
        ("owner_epoch", models.PositiveBigIntegerField()),
        ("created_at", models.DateTimeField(auto_now_add=True)),
    ]


class Migration(migrations.Migration):
    dependencies = [
        ("demand", "0004_products"),
        ("deployments", "0002_deployment_decisions"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.AddField(
            model_name="productrevision", name="metadata_schema",
            field=fk("configuration.revision", null=True, blank=True),
        ),
        migrations.CreateModel(
            name="ProductRelease",
            fields=[
                ("id", pk()), ("revision", fk("demand.productrevision")),
                ("product", fk("demand.product")), ("version", models.CharField(max_length=80)),
                *receipt_fields(),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("product", "version"), name="demand_product_release_unique",
            )]},
        ),
        migrations.CreateModel(
            name="ReleaseArtifact",
            fields=[
                ("id", pk()), ("release", fk("demand.productrelease", related_name="artifacts")),
                ("component", fk("demand.productcomponent")), ("key", models.SlugField(max_length=80)),
                ("sha256", models.CharField(max_length=64)),
                ("source_revision", models.CharField(max_length=40)),
                ("package_decision", fk("demand.packagedecision")),
                ("pull_observation", fk("demand.pullobservation")),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("release", "component", "key"), name="demand_release_artifact_unique",
            )]},
        ),
        migrations.CreateModel(
            name="ReleaseInstallation",
            fields=[
                ("id", pk()), ("artifact", fk("demand.releaseartifact", related_name="installations")),
                ("plan", fk("deployments.deploymentplan")), ("target", models.CharField(max_length=80)),
                *receipt_fields(),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("artifact", "plan", "target"), name="demand_release_installation_unique",
            )]},
        ),
    ]
