import logging
from urllib.parse import urlsplit

import pytest
from django.core import mail
from django.core.cache import cache
from django.test import Client, override_settings

from arthexis.password_recovery import SingleUsePasswordForm, ResetConflict
from arthexis.request_logging import RecoveryLogFilter


@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver", "arthexis.com"],
                   SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True)
def test_public_surface():
    c = Client()
    home = c.get("/")
    assert home.status_code == 200
    assert b"<h1>Arthexis</h1>" in home.content
    assert b"This site is available to authorized users." not in home.content
    assert c.get("/_public-web-ready/").status_code == 204
    assert c.get("/health/").status_code == 200
    for path in ("/admin/", "/README.md", "/docs/operator-guide.md", "/ocpp/health/"):
        assert c.get(path).status_code == 404
    r = c.get("/workbench/login/", secure=True)
    assert r.status_code == 200
    assert b'href="/workbench/recovery/"' in r.content
    assert r.cookies["csrftoken"]["secure"]
    assert "no-store" in r["Cache-Control"]
    assert c.get("/workbench/recovery/").status_code == 200


@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver", "arthexis.com"],
                   RECOVERY_ORIGIN="https://arthexis.com", RECOVERY_EMAIL_ENABLED=True,
                   EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   EMAIL_HOST="smtp.example.invalid", EMAIL_HOST_USER="fixture",
                   EMAIL_HOST_PASSWORD="fixture", DEFAULT_FROM_EMAIL="site@example.invalid",
                   PASSWORD_RESET_TIMEOUT=1800)
def test_link_only_setup_and_replay(django_user_model):
    cache.clear()
    u = django_user_model.objects.create_superuser(username="admin", email="admin@example.invalid")
    assert not u.has_usable_password()
    c = Client()
    assert c.post("/workbench/recovery/", {"email": u.email}).status_code == 302
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [u.email]
    link = next(line for line in mail.outbox[0].body.splitlines() if line.startswith("https://"))
    parsed = urlsplit(link)
    assert parsed.netloc == "arthexis.com"
    assert parsed.path.startswith("/workbench/recovery/confirm/")
    r = c.get(parsed.path)
    assert r.status_code == 302
    safe = r["Location"]
    assert "set-password" in safe
    password = "not-a-real-password!123"
    r = c.post(safe, {"new_password1": password, "new_password2": password})
    assert r.status_code == 302
    u.refresh_from_db()
    assert u.check_password(password)
    assert b"Recovery link unavailable" in Client().get(parsed.path).content
    assert password not in mail.outbox[0].body


@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver", "arthexis.com"],
                   RECOVERY_EMAIL_ENABLED=False)
def test_unconfigured_delivery_is_generic(django_user_model):
    cache.clear()
    django_user_model.objects.create_superuser(username="admin", email="admin@example.invalid")
    c = Client()
    a = c.post("/workbench/recovery/", {"email": "admin@example.invalid"})
    b = c.post("/workbench/recovery/", {"email": "other@example.invalid"})
    assert a.status_code == b.status_code == 302
    assert a["Location"] == b["Location"]


def test_recovery_logging_redaction():
    record = logging.LogRecord("django.request", logging.WARNING, "", 0,
                               "Not Found: %s", ("/workbench/recovery/confirm/abc/secret-token/",), None)
    assert RecoveryLogFilter().filter(record)
    assert "secret-token" not in record.getMessage()


@pytest.mark.django_db
def test_concurrent_password_change_invalidates_form(django_user_model):
    user = django_user_model.objects.create_superuser(username="admin", email="admin@example.invalid")
    form = SingleUsePasswordForm(user, {"new_password1": "fixture-new-password-1",
                                       "new_password2": "fixture-new-password-1"})
    assert form.is_valid()
    django_user_model.objects.filter(pk=user.pk).update(password="changed")
    with pytest.raises(ResetConflict):
        form.save()


@pytest.mark.django_db
@pytest.mark.parametrize("email", ["owner@example.invalid", ""])
def test_recovery_requires_unique_email_at_commit(django_user_model, email):
    owner = django_user_model.objects.create_superuser(username="owner", email=email)
    form = SingleUsePasswordForm(owner, {"new_password1": "fixture-new-password-1",
                                         "new_password2": "fixture-new-password-1"})
    assert form.is_valid()
    other = django_user_model.objects.create_user(username="other", email="OWNER@example.invalid")
    with pytest.raises(ResetConflict):
        form.save()
    owner.refresh_from_db()
    other.refresh_from_db()
    assert not owner.has_usable_password()
    assert not other.has_usable_password()


@pytest.mark.django_db
def test_recovery_rejects_duplicate_and_non_admin_addresses(django_user_model):
    from arthexis.password_recovery import AdministratorResetForm
    email = "unique@example.invalid"
    staff = django_user_model.objects.create_superuser(username="admin", email=email)
    assert list(AdministratorResetForm().get_users(email)) == [staff]
    django_user_model.objects.create_user(username="ordinary", email=email)
    assert not list(AdministratorResetForm().get_users(email))
    django_user_model.objects.create_user(username="other", email="other@example.invalid")
    assert not list(AdministratorResetForm().get_users("other@example.invalid"))


@pytest.mark.django_db
@override_settings(PASSWORD_RESET_TIMEOUT=0, PUBLIC_WEB=True)
def test_expired_link_cannot_set_password(django_user_model):
    from datetime import datetime, timedelta
    from unittest.mock import patch
    from django.contrib.auth.tokens import default_token_generator
    from django.urls import reverse
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode
    user = django_user_model.objects.create_superuser(username="admin", email="admin@example.invalid")
    with patch.object(default_token_generator, "_now", return_value=datetime.now() - timedelta(minutes=2)):
        token = default_token_generator.make_token(user)
    path = reverse("password_reset_confirm", kwargs={
        "uidb64": urlsafe_base64_encode(force_bytes(user.pk)), "token": token})
    assert b"Recovery link unavailable" in Client().get(path).content


@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["arthexis.com"],
                   RECOVERY_EMAIL_ENABLED=False, SECURE_REFERRER_POLICY="strict-origin")
def test_https_recovery_csrf_origin_validation():
    c = Client(enforce_csrf_checks=True, HTTP_HOST="arthexis.com")
    response = c.get("/workbench/recovery/", secure=True)
    assert response["Referrer-Policy"] == "strict-origin"
    data = {"email": "fixture@example.invalid",
            "csrfmiddlewaretoken": response.cookies["csrftoken"].value}
    for origin in ("null", "https://untrusted.example.invalid"):
        assert c.post("/workbench/recovery/", data, secure=True, HTTP_ORIGIN=origin).status_code == 403
    assert c.post("/workbench/recovery/", data, secure=True, HTTP_ORIGIN="https://arthexis.com").status_code == 302
    assert c.post("/workbench/recovery/", data, secure=True, HTTP_REFERER="https://arthexis.com/").status_code == 302
