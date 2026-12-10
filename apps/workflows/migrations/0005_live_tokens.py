import django.db.models.deletion
from django.db import migrations, models


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def fk(to, **kwargs):
    return models.ForeignKey(to=to, on_delete=django.db.models.deletion.PROTECT, **kwargs)


def one(to, **kwargs):
    return models.OneToOneField(to=to, on_delete=django.db.models.deletion.PROTECT, **kwargs)


class Migration(migrations.Migration):
    dependencies = [("workflows", "0004_designer")]
    operations = [
        migrations.CreateModel(name="TokenGroup", fields=[
            ("id", pk()), ("node", models.SlugField(max_length=80)),
            ("iteration", models.PositiveIntegerField()),
            ("parent", fk("workflows.workflowinstance", related_name="token_groups")),
            ("opened", one("workflows.transition")),
        ], options={"constraints": [models.UniqueConstraint(
            fields=("parent", "node", "iteration"), name="workflow_group_unique",
        )]}),
        migrations.CreateModel(name="ChildToken", fields=[
            ("id", pk()), ("name", models.SlugField(max_length=80)),
            ("group", fk("workflows.tokengroup", related_name="tokens")),
            ("instance", one("workflows.workflowinstance", related_name="parent_token")),
        ], options={"constraints": [models.UniqueConstraint(
            fields=("group", "name"), name="workflow_token_unique",
        )]}),
        migrations.CreateModel(name="GroupSettlement", fields=[
            ("id", pk()), ("group", one("workflows.tokengroup", related_name="settlement")),
            ("transition", one("workflows.transition")),
            ("result", models.CharField(max_length=16)),
            ("evidence", models.JSONField()), ("digest", models.CharField(max_length=64)),
        ]),
    ]
