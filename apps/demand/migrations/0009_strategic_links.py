import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def fk(to, **kwargs):
    return models.ForeignKey(to=to, on_delete=django.db.models.deletion.PROTECT, **kwargs)


class Migration(migrations.Migration):
    dependencies = [
        ("demand", "0008_strategic_items"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="StrategicLinkSet",
            fields=[
                ("id", pk()), ("revision", fk("demand.strategicrevision", related_name="link_sets")),
                ("number", models.PositiveIntegerField()), ("reason", models.CharField(max_length=240)),
                ("command_id", models.UUIDField(unique=True)), ("digest", models.CharField(max_length=64)),
                ("actor", fk(settings.AUTH_USER_MODEL)), ("owner_epoch", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("revision", "number"), name="demand_strategic_linkset_unique",
            )]},
        ),
        migrations.CreateModel(
            name="StrategicLink",
            fields=[
                ("id", pk()), ("link_set", fk("demand.strategiclinkset", related_name="links")),
                ("kind", models.CharField(max_length=24)), ("target_id", models.PositiveBigIntegerField()),
                ("repository", fk("demand.repository", null=True, blank=True)),
                ("component", fk("demand.productcomponent", null=True, blank=True)),
                ("demand", fk("demand.demanditem", null=True, blank=True)),
                ("issue", fk("demand.issue", null=True, blank=True)),
                ("pull", fk("demand.pullrequest", null=True, blank=True)),
                ("package", fk("demand.package", null=True, blank=True)),
                ("package_decision", fk("demand.packagedecision", null=True, blank=True)),
                ("release", fk("demand.productrelease", null=True, blank=True)),
                ("artifact", fk("demand.releaseartifact", null=True, blank=True)),
                ("pull_observation", fk("demand.pullobservation", null=True, blank=True)),
                ("prerequisite", fk("demand.strategicrevision", null=True, blank=True)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=("link_set", "kind", "target_id"), name="demand_strategic_link_unique"),
                models.CheckConstraint(condition=(
            models.Q(kind="repository", repository__isnull=False, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True) |
            models.Q(kind="component", repository__isnull=True, component__isnull=False, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True) |
            models.Q(kind="demand", repository__isnull=True, component__isnull=True, demand__isnull=False, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True) |
            models.Q(kind="issue", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=False, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True) |
            models.Q(kind="pull", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=False, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True) |
            models.Q(kind="package", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=False, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True) |
            models.Q(kind="package_decision", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=False, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True) |
            models.Q(kind="release", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=False, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True) |
            models.Q(kind="artifact", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=False, pull_observation__isnull=True, prerequisite__isnull=True) |
            models.Q(kind="pull_observation", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=False, prerequisite__isnull=True) |
            models.Q(kind="prerequisite", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=False)
                ), name="demand_strategic_link_one_target"),
                models.CheckConstraint(condition=(
            models.Q(kind="repository", target_id=models.F("repository")) |
            models.Q(kind="component", target_id=models.F("component")) |
            models.Q(kind="demand", target_id=models.F("demand")) |
            models.Q(kind="issue", target_id=models.F("issue")) |
            models.Q(kind="pull", target_id=models.F("pull")) |
            models.Q(kind="package", target_id=models.F("package")) |
            models.Q(kind="package_decision", target_id=models.F("package_decision")) |
            models.Q(kind="release", target_id=models.F("release")) |
            models.Q(kind="artifact", target_id=models.F("artifact")) |
            models.Q(kind="pull_observation", target_id=models.F("pull_observation")) |
            models.Q(kind="prerequisite", target_id=models.F("prerequisite"))
                ), name="demand_strategic_link_target_match"),
            ]},
        ),
        migrations.CreateModel(
            name="StrategicAcceptance",
            fields=[
                ("id", pk()), ("link_set", fk("demand.strategiclinkset", related_name="acceptances")),
                ("command_id", models.UUIDField(unique=True)), ("evidence", models.JSONField()),
                ("evidence_digest", models.CharField(max_length=64)), ("request_digest", models.CharField(max_length=64)),
                ("actor", fk(settings.AUTH_USER_MODEL)), ("owner_epoch", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
    ]
