from datetime import timedelta
from unittest.mock import patch
import pytest
from django.core.mail import EmailMessage
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone
from apps.base.models import MailProvider, MailMessage, MailDelivery
from arthexis.mail_provider import configure, enqueue, drain_one, recovery_send
from apps.governance.services import bootstrap_owner


@pytest.fixture
def provider(db):
    return MailProvider.objects.create(name="fixture", kind="gway", sender="from@example.invalid", enabled=True)


@pytest.mark.django_db
def test_owner_configuration(django_user_model):
    owner = django_user_model.objects.create_superuser(username="owner")
    other = django_user_model.objects.create_superuser(username="other")
    bootstrap_owner(actor=owner)
    with pytest.raises(PermissionDenied):
        configure(actor=other, name="fixture", sender="from@example.invalid")
    assert configure(actor=owner, name="fixture", sender="from@example.invalid").enabled is False


def test_queue_and_recovery(provider):
    with patch("arthexis.gway_mail.configured", return_value=True), \
            patch("arthexis.gway_mail.submit", side_effect=lambda p: {
                "request_id": p["request_id"], "state": "accepted"}) as send:
        row = enqueue(EmailMessage("Fixture", "ordinary body", provider.sender, ["to@example.invalid"]))
        assert drain_one(row.pk)
        assert not drain_one(row.pk)
        row.refresh_from_db()
        assert row.state == "accepted" and row.body == ""
        assert recovery_send("to@example.invalid", "Recovery", "fixture token")
        assert MailMessage.objects.count() == 1
        assert MailDelivery.objects.count() == 2
        assert send.call_count == 2


def test_uncertain_and_expired(provider):
    with patch("arthexis.gway_mail.configured", return_value=True), \
            patch("arthexis.gway_mail.submit", side_effect=TimeoutError) as send:
        msg = EmailMessage("Fixture", "ordinary body", provider.sender, ["to@example.invalid"])
        row = enqueue(msg)
        assert not drain_one(row.pk)
        assert not drain_one(row.pk)
        row.refresh_from_db()
        assert row.state == "uncertain" and row.body == ""
        old = enqueue(msg)
        MailMessage.objects.filter(pk=old.pk).update(expires_at=timezone.now()-timedelta(seconds=1))
        assert not drain_one(old.pk)
        send.assert_called_once()


def test_web_recovery_and_seed_never_contact_bastion(provider, django_user_model, settings):
    from django.test import Client
    from django.core.management import call_command
    from django.core.cache import cache
    from apps.base.models import RecoveryMailRequest
    settings.PUBLIC_WEB = True
    settings.MAIL_PROVIDER_MODE = "gway"
    settings.RECOVERY_EMAIL_ENABLED = True
    settings.RECOVERY_ORIGIN = "https://arthexis.com"
    settings.ALLOWED_HOSTS = ["testserver", "arthexis.com"]
    settings.DEFAULT_ADMIN_EMAIL = ""
    cache.clear()
    user = django_user_model.objects.create_superuser(username="admin", email="to@example.invalid")
    with patch("arthexis.gway_mail.configured", return_value=True), \
            patch("arthexis.gway_mail.request", side_effect=AssertionError("network on web path")) as net:
        call_command("seed")
        c = Client()
        for _ in range(2):
            assert c.post("/workbench/recovery/", {"email": user.email}).status_code == 302
        net.assert_not_called()
    row = RecoveryMailRequest.objects.get()
    assert row.user_id == user.pk and row.state == "pending"
    assert MailMessage.objects.count() == MailDelivery.objects.count() == 0


def test_worker_defers_when_offline(provider, settings):
    from django.core.management import call_command
    settings.MAIL_PROVIDER_MODE = "gway"
    settings.RECOVERY_EMAIL_ENABLED = False
    row = enqueue(EmailMessage("Fixture", "ordinary body", provider.sender, ["to@example.invalid"]))
    with patch("arthexis.gway_mail.configured", return_value=True), \
            patch("arthexis.gway_mail.reachable", return_value=False) as probe, \
            patch("arthexis.gway_mail.submit") as send:
        call_command("mail_drain")
        probe.assert_called_once()
        send.assert_not_called()
    row.refresh_from_db()
    assert row.state == "pending" and row.body == "ordinary body"
    assert MailDelivery.objects.count() == 0


@pytest.mark.django_db
def test_provider_priority_across_workbench_and_cli(client, django_user_model):
    from io import StringIO
    from django.core.management import call_command, CommandError
    from django.urls import reverse

    owner = django_user_model.objects.create_superuser(username="owner")
    bootstrap_owner(actor=owner)
    client.force_login(owner)
    data = {"name": "fixture", "sender": "from@example.invalid"}

    def apply(**options):
        call_command("mail_provider", owner_id=owner.pk, enable=True, confirm_local_operator=True,
                     stdout=StringIO(), **data, **options)

    with patch("arthexis.gway_mail.submit") as send, patch("arthexis.gway_mail.reachable") as probe:
        apply()
        assert MailProvider.objects.get().priority == 100
        response = client.post(reverse("admin:mail-providers"),
                               {**data, "enabled": "on", "priority": 17}, secure=True)
        assert response.status_code == 200
        apply()
        assert MailProvider.objects.get().priority == 17
        for priority in (0, 10000):
            apply(priority=priority)
            assert MailProvider.objects.get().priority == priority
        for invalid in (-1, 10001):
            with pytest.raises(CommandError):
                apply(priority=invalid)
            with pytest.raises(ValidationError):
                configure(actor=owner, priority=invalid, **data)
        assert MailProvider.objects.get().priority == 10000
        assert not MailDelivery.objects.exists()
        send.assert_not_called()
        probe.assert_not_called()
