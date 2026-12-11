import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("demand", "0011_dependency_graph")]
    operations = [
        migrations.AddField(model_name="dependencysnapshot", name="work_count", field=models.PositiveIntegerField(default=0)),
        migrations.AddField(model_name="dependencysnapshot", name="seal_version", field=models.PositiveSmallIntegerField(default=1)),
        migrations.AddField(model_name="dependencysnapshot", name="freshness_days", field=models.PositiveSmallIntegerField(default=7)),
        migrations.CreateModel(
            name="DependencyWork",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("snapshot", models.ForeignKey(to="demand.dependencysnapshot", related_name="work", on_delete=django.db.models.deletion.PROTECT)),
                ("repository", models.ForeignKey(to="demand.repository", on_delete=django.db.models.deletion.PROTECT)),
                ("kind", models.CharField(max_length=8)),
                ("issue", models.ForeignKey(to="demand.issue", null=True, on_delete=django.db.models.deletion.PROTECT)),
                ("pull", models.ForeignKey(to="demand.pullrequest", null=True, on_delete=django.db.models.deletion.PROTECT)),
                ("native_id", models.PositiveBigIntegerField()),
                ("observation", models.JSONField()),
                ("digest", models.CharField(max_length=64)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=("snapshot", "kind", "native_id"), name="demand_graph_work_unique"),
                models.CheckConstraint(condition=(
                    models.Q(kind="issue", issue__isnull=False, pull__isnull=True, native_id=models.F("issue_id"))
                    | models.Q(kind="pull", issue__isnull=True, pull__isnull=False, native_id=models.F("pull_id"))
                ), name="demand_graph_work_identity"),
            ]},
        ),
    ]
