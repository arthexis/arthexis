import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="FederationIdentity", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("slot", models.PositiveSmallIntegerField(default=1, editable=False, unique=True)),
            ("instance_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
            ("command_id", models.UUIDField(unique=True)),
            ("actor", models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT)),
            ("owner_epoch", models.PositiveBigIntegerField()),
            ("created_at", models.DateTimeField(auto_now_add=True)),
        ], options={"constraints": [models.CheckConstraint(condition=models.Q(slot=1),
            name="integration_federation_single_identity")]}),
        migrations.CreateModel(name="PeerConsent", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("identity", models.ForeignKey(to="integrations.federationidentity", on_delete=django.db.models.deletion.PROTECT)),
            ("peer_id", models.UUIDField()), ("number", models.PositiveIntegerField()),
            ("status", models.CharField(max_length=12)), ("inbound", models.JSONField()),
            ("outbound", models.JSONField()), ("command_id", models.UUIDField(unique=True)),
            ("request_digest", models.CharField(max_length=64)),
            ("actor", models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT)),
            ("owner_epoch", models.PositiveBigIntegerField()), ("namespace", models.UUIDField()),
            ("created_at", models.DateTimeField(auto_now_add=True)),
        ], options={"constraints": [
            models.UniqueConstraint(fields=("identity", "peer_id", "number"), name="integration_peer_consent_revision"),
            models.CheckConstraint(condition=models.Q(status__in=("proposed", "revoked")), name="integration_peer_consent_status"),
        ]}),
    ]
