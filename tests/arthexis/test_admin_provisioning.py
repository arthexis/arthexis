from io import StringIO
from unittest.mock import patch

import pytest
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import override_settings

from apps.base.models import AdministratorSetup
from apps.governance.models import OwnerState
from arthexis.admin_provisioning import provision

EMAIL = "admin@example.invalid"


@pytest.mark.django_db
@override_settings(DEFAULT_ADMIN_EMAIL=EMAIL, RECOVERY_EMAIL_ENABLED=False)
def test_seed_is_idempotent_and_never_resets():
    call_command("seed")
    owner = OwnerState.objects.get(pk=1)
    user = owner.owner
    assert user.username == "admin" and user.email == EMAIL
    assert not user.has_usable_password()
    assert AdministratorSetup.objects.get(user=user).state == "pending"
    user.set_password("fixture-only-password")
    user.save()
    call_command("seed")
    user.refresh_from_db()
    assert user.check_password("fixture-only-password")
    assert OwnerState.objects.get(pk=1).owner_id == user.pk
    assert AdministratorSetup.objects.count() == 1


@pytest.mark.django_db
def test_existing_owner_and_identity_conflicts(django_user_model):
    existing = django_user_model.objects.create_user(username="admin", email=EMAIL)
    with pytest.raises(ValidationError):
        provision("admin", EMAIL, initial_owner=True)
    existing.refresh_from_db()
    assert not existing.is_superuser and not OwnerState.objects.exists()


@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver", "arthexis.com"],
                   RECOVERY_ORIGIN="https://arthexis.com", RECOVERY_EMAIL_ENABLED=True,
                   EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   EMAIL_HOST="smtp.example.invalid", EMAIL_HOST_USER="fixture",
                   EMAIL_HOST_PASSWORD="fixture", DEFAULT_FROM_EMAIL="site@example.invalid")
def test_delivery_once_and_explicit_reset():
    u, _ = provision("admin", EMAIL, initial_owner=True)
    out = StringIO()
    for _ in range(2):
        call_command("administrator_account", "--deliver-pending", "--confirm-local-operator", stdout=out)
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [EMAIL]
    assert "https://arthexis.com/workbench/recovery/confirm/" in mail.outbox[0].body
    assert "https://" not in out.getvalue()
    assert AdministratorSetup.objects.get(user=u).state == "sent"
    call_command("administrator_account", "--reset", "admin", "--confirm-local-operator", stdout=out)
    assert len(mail.outbox) == 2
    u.refresh_from_db()
    assert not u.has_usable_password()


@pytest.mark.django_db
def test_ambiguous_delivery_not_replayed():
    u, _ = provision("admin", EMAIL)
    from apps.base.management.commands.administrator_account import deliver_pending
    with patch("apps.base.management.commands.administrator_account.delivery_ready", return_value=True), \
            patch("apps.base.management.commands.administrator_account.send_recovery_link", return_value=False) as send:
        deliver_pending()
        deliver_pending()
    assert send.call_count == 1
    assert AdministratorSetup.objects.get(user=u).state == "uncertain"


@pytest.mark.django_db
@override_settings(DEFAULT_ADMIN_EMAIL=EMAIL, RECOVERY_EMAIL_ENABLED=False)
def test_seed_preserves_renamed_owner_and_retired_admin(django_user_model):
    from apps.governance import operator_sessions
    from apps.governance.services import link_account

    call_command("seed")
    state = OwnerState.objects.get(pk=1)
    owner = state.owner
    owner.set_password("fixture-owner-password")
    owner.save()
    account = link_account(actor=owner, provider="gway-remote", subject="a" * 24)
    bound = operator_sessions.enroll(account_id=account.pk, expected_epoch=state.epoch,
                                     expected_version=account.version)
    operator_sessions.rename_human_owner(expected_epoch=state.epoch, expected_username="admin")

    for _ in range(2):
        call_command("seed")
    updated = OwnerState.objects.get(pk=1)
    assert (updated.owner_id, updated.epoch, updated.context_namespace) == (
        state.owner_id, state.epoch, state.context_namespace)
    assert updated.owner.username == "arthexis" and updated.owner.email == EMAIL
    assert updated.owner.check_password("fixture-owner-password")
    assert operator_sessions.valid_binding(bound, updated)
    assert AdministratorSetup.objects.filter(user=owner).count() == 1
    retired = django_user_model.objects.get(username="admin")
    assert not retired.is_active and not retired.is_staff and not retired.is_superuser
    assert not retired.has_usable_password() and not retired.email
    assert django_user_model.objects.count() == 3

    with override_settings(DEFAULT_ADMIN_EMAIL="different@example.invalid"):
        with pytest.raises(ValidationError):
            call_command("seed")
    updated.refresh_from_db()
    assert updated.owner_id == state.owner_id and updated.owner.email == EMAIL
    retired.refresh_from_db()
    assert not retired.is_active and not retired.has_usable_password()
    assert django_user_model.objects.count() == 3
