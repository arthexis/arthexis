import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def pk():
    return models.BigAutoField(
        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
    )


def user(**kwargs):
    return models.ForeignKey(
        to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT,
        **kwargs,
    )


class Migration(migrations.Migration):
    initial = True
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("configuration", "0001_initial"),
    ]
    operations = [
        migrations.CreateModel(
            name="OwnerState",
            fields=[
                ("id", models.PositiveSmallIntegerField(default=1, editable=False,
                                                        primary_key=True, serialize=False)),
                ("epoch", models.PositiveBigIntegerField(default=1)),
                ("owner", user()),
            ],
            options={"constraints": [models.CheckConstraint(
                condition=models.Q(id=1), name="governance_single_owner",
            )]},
        ),
        migrations.CreateModel(
            name="Delegation",
            fields=[
                ("id", pk()),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("task", models.SlugField(max_length=80)),
                ("capabilities", models.JSONField()),
                ("expires_at", models.DateTimeField()),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("version", models.PositiveIntegerField(default=1)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("recipient", user(related_name="+")),
            ],
        ),
        migrations.CreateModel(
            name="ExternalAccount",
            fields=[
                ("id", pk()),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("provider", models.SlugField(max_length=80)),
                ("subject", models.CharField(max_length=160)),
                ("credential_ref", models.UUIDField(blank=True, null=True)),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("version", models.PositiveIntegerField(default=1)),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("owner_epoch", "provider", "subject"),
                name="governance_account_unique",
            )]},
        ),
        migrations.CreateModel(
            name="GovernanceEvent",
            fields=[
                ("id", pk()),
                ("owner_epoch", models.PositiveBigIntegerField()),
                ("origin", models.CharField(default="authenticated", max_length=24)),
                ("local_uid", models.PositiveBigIntegerField(blank=True, null=True)),
                ("operation", models.CharField(max_length=100)),
                ("resource", models.CharField(max_length=180)),
                ("task", models.CharField(blank=True, max_length=80)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", user()),
                ("delegation", models.ForeignKey(
                    null=True, on_delete=django.db.models.deletion.PROTECT,
                    to="governance.delegation",
                )),
            ],
        ),
    ]
