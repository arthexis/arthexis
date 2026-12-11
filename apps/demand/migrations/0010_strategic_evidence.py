from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("demand", "0009_strategic_links"),
        ("workflows", "0005_live_tokens"),
        ("configuration", "0001_initial"),
    ]
    operations = [
        migrations.AddField(model_name="strategicrevision", name="metadata", field=models.JSONField(default=dict)),
        migrations.AddField(model_name="strategicrevision", name="metadata_schema",
            field=models.ForeignKey(to="configuration.revision", null=True, blank=True, on_delete=django.db.models.deletion.PROTECT)),
        migrations.RemoveConstraint(model_name="strategiclink", name="demand_strategic_link_one_target"),
        migrations.RemoveConstraint(model_name="strategiclink", name="demand_strategic_link_target_match"),
        migrations.AddField(model_name="strategiclink", name="slice", field=models.ForeignKey(to="demand.packageline", null=True, blank=True, on_delete=django.db.models.deletion.PROTECT)),
        migrations.AddField(model_name="strategiclink", name="workflow", field=models.ForeignKey(to="workflows.workflowinstance", null=True, blank=True, on_delete=django.db.models.deletion.PROTECT)),
        migrations.AddField(model_name="strategiclink", name="workflow_revision", field=models.ForeignKey(to="workflows.workflowrevision", null=True, blank=True, on_delete=django.db.models.deletion.PROTECT)),
        migrations.AddField(model_name="strategiclink", name="transition", field=models.ForeignKey(to="workflows.transition", null=True, blank=True, on_delete=django.db.models.deletion.PROTECT)),
        migrations.AddField(model_name="strategiclink", name="simulation", field=models.ForeignKey(to="workflows.simulationreceipt", null=True, blank=True, on_delete=django.db.models.deletion.PROTECT)),
        migrations.AddConstraint(model_name="strategiclink", constraint=models.CheckConstraint(condition=(
                models.Q(kind="repository", repository__isnull=False, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="component", repository__isnull=True, component__isnull=False, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="demand", repository__isnull=True, component__isnull=True, demand__isnull=False, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="issue", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=False, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="pull", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=False, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="package", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=False, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="package_decision", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=False, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="release", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=False, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="artifact", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=False, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="pull_observation", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=False, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="prerequisite", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=False, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="slice", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=False, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="workflow", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=False, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="workflow_revision", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=False, transition__isnull=True, simulation__isnull=True) |
                models.Q(kind="transition", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=False, simulation__isnull=True) |
                models.Q(kind="simulation", repository__isnull=True, component__isnull=True, demand__isnull=True, issue__isnull=True, pull__isnull=True, package__isnull=True, package_decision__isnull=True, release__isnull=True, artifact__isnull=True, pull_observation__isnull=True, prerequisite__isnull=True, slice__isnull=True, workflow__isnull=True, workflow_revision__isnull=True, transition__isnull=True, simulation__isnull=False)
        ), name="demand_strategic_link_one_target")),
        migrations.AddConstraint(model_name="strategiclink", constraint=models.CheckConstraint(condition=(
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
                models.Q(kind="prerequisite", target_id=models.F("prerequisite")) |
                models.Q(kind="slice", target_id=models.F("slice")) |
                models.Q(kind="workflow", target_id=models.F("workflow")) |
                models.Q(kind="workflow_revision", target_id=models.F("workflow_revision")) |
                models.Q(kind="transition", target_id=models.F("transition")) |
                models.Q(kind="simulation", target_id=models.F("simulation"))
        ), name="demand_strategic_link_target_match")),
    ]
