import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def fk(to, **kwargs):
    return models.ForeignKey(to=to, on_delete=django.db.models.deletion.PROTECT, **kwargs)


def authority():
    return [("command_id", models.UUIDField(unique=True)),
            ("actor", fk(settings.AUTH_USER_MODEL)), ("owner_epoch", models.PositiveBigIntegerField()),
            ("created_at", models.DateTimeField(auto_now_add=True))]


class Migration(migrations.Migration):
    dependencies = [("demand", "0016_portfolio_workspace"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="FeedbackQuota", fields=[("id", pk()), ("product", fk("demand.product")),
            ("day", models.DateField())], options={"constraints": [
                models.UniqueConstraint(fields=("product", "day"), name="demand_feedback_quota_day")]}),
        migrations.CreateModel(name="FeedbackCohort", fields=[("id", pk()), ("product", fk("demand.product")),
            ("release", fk("demand.productrelease")), ("component", fk("demand.productcomponent")),
            ("kind", models.CharField(max_length=16)), ("code", models.CharField(max_length=32)),
            ("fingerprint", models.CharField(max_length=64)), ("created_at", models.DateTimeField(auto_now_add=True))]),
        migrations.AddConstraint(model_name="feedbackcohort", constraint=models.UniqueConstraint(fields=("fingerprint",),
            name="demand_feedback_fingerprint_unique")),
        migrations.AlterField(model_name="feedbackcohort", name="fingerprint", field=models.CharField(max_length=64, unique=True)),
        migrations.RemoveConstraint(model_name="feedbackcohort", name="demand_feedback_fingerprint_unique"),
        migrations.CreateModel(name="FeedbackReceipt", fields=[("id", pk()),
            ("cohort", fk("demand.feedbackcohort", related_name="receipts")), ("product", fk("demand.product")),
            ("reporter_digest", models.CharField(max_length=64)), ("event_id", models.UUIDField()),
            ("receipt_id", models.UUIDField(unique=True)), ("request_digest", models.CharField(max_length=64)),
            ("severity", models.CharField(max_length=12)), ("observed_at", models.DateTimeField()),
            ("received_at", models.DateTimeField(auto_now_add=True))], options={"constraints": [
                models.UniqueConstraint(fields=("product", "reporter_digest", "event_id"), name="demand_feedback_event_unique")],
                "indexes": [models.Index(fields=("product", "received_at"), name="demand_feedback_daily_idx"),
                    models.Index(fields=("product", "reporter_digest", "received_at"), name="demand_feedback_reporter_idx")]}),
        migrations.CreateModel(name="FeedbackText", fields=[("id", pk()),
            ("receipt", models.OneToOneField(to="demand.feedbackreceipt", related_name="text", on_delete=django.db.models.deletion.PROTECT)),
            ("summary", models.CharField(max_length=240)), ("expires_at", models.DateTimeField())]),
        migrations.CreateModel(name="FeedbackTriage", fields=[("id", pk()),
            ("cohort", fk("demand.feedbackcohort", related_name="triage")), ("number", models.PositiveIntegerField()),
            ("status", models.CharField(max_length=16)), ("demand", fk("demand.demanditem", null=True)),
            ("issue", fk("demand.issue", null=True)), ("reason", models.CharField(max_length=240)),
            ("request_digest", models.CharField(max_length=64)), *authority()],
            options={"constraints": [models.UniqueConstraint(fields=("cohort", "number"), name="demand_feedback_triage_number")]}),
        migrations.CreateModel(name="FeedbackErasure", fields=[("id", pk()),
            ("receipt", models.OneToOneField(to="demand.feedbackreceipt", on_delete=django.db.models.deletion.PROTECT)),
            *authority()]),
    ]
