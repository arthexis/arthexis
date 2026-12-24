"""Link-only recovery for uniquely registered active administrator addresses."""

import hashlib
import logging
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm, SetPasswordForm
from django.contrib.auth.views import (
    PasswordResetCompleteView, PasswordResetConfirmView, PasswordResetDoneView,
    PasswordResetView,
)
from django.core.cache import cache
from django.core.mail import EmailMultiAlternatives
from django.contrib.auth.tokens import default_token_generator
from django.db.models import Exists
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.http import HttpResponseRedirect
from django.urls import path, reverse_lazy

from arthexis.mail_transport import mail_ready
from arthexis.public_web import public_view
from arthexis.request_logging import client_ip


def recovery_domain():
    origin = urlsplit(settings.RECOVERY_ORIGIN)
    if (origin.scheme != "https" or not origin.hostname or origin.netloc != origin.hostname
            or origin.path or origin.query or origin.fragment
            or origin.hostname not in settings.ALLOWED_HOSTS):
        return None
    return origin.hostname


def delivery_ready():
    if not (settings.PUBLIC_WEB and settings.RECOVERY_EMAIL_ENABLED and recovery_domain()):
        return False
    if settings.MAIL_PROVIDER_MODE == "gway":
        from arthexis.mail_provider import available
        return available()
    return mail_ready()


def eligible(user):
    return user is not None and user.is_active and user.is_staff and user.is_superuser


def send_recovery_link(user):
    """Deliver only to the uniquely registered address; never return a token."""
    if not delivery_ready() or not eligible(user) or not user.email:
        return False
    if get_user_model().objects.filter(email__iexact=user.email).count() != 1:
        return False
    context = {
        "email": user.email, "domain": recovery_domain(), "protocol": "https",
        "uid": urlsafe_base64_encode(force_bytes(user.pk)),
        "token": default_token_generator.make_token(user), "user": user,
    }
    try:
        subject = "".join(render_to_string("admin/recovery_subject.txt", context).splitlines())
        body = render_to_string("admin/recovery_email.txt", context)
        if settings.MAIL_PROVIDER_MODE == "gway":
            from arthexis.mail_provider import recovery_send
            return recovery_send(user.email, subject, body)
        return EmailMultiAlternatives(subject, body, settings.DEFAULT_FROM_EMAIL,
                                      [user.email]).send(fail_silently=False) == 1
    except Exception:
        # Transport errors may contain message content. Never log exception text.
        logging.getLogger(__name__).warning("Administrator recovery email delivery unconfirmed")
        return False


class AdministratorResetForm(PasswordResetForm):
    def get_users(self, email):
        users = list(get_user_model()._default_manager.filter(email__iexact=email))
        if len(users) == 1 and eligible(users[0]):
            yield users[0]

    def save(self, **kwargs):
        if not delivery_ready():
            return
        for user in self.get_users(self.cleaned_data["email"]):
            if settings.MAIL_PROVIDER_MODE == "gway":
                from arthexis.mail_provider import enqueue_recovery
                enqueue_recovery(user)
            else:
                send_recovery_link(user)


def within_budget(ip, *, scope="recovery", limit=3, total=30):
    # Single supervised process; bounded per-client and aggregate email requests.
    for key, limit in ((scope + ":global", total),
                       (scope + ":ip:" + hashlib.sha256(ip.encode()).hexdigest(), limit)):
        cache.add(key, 0, 900)
        try:
            if cache.incr(key) > limit:
                return False
        except ValueError:
            return False
    return True


class AdministratorResetView(PasswordResetView):
    form_class = AdministratorResetForm
    template_name = "admin/recovery_form.html"
    email_template_name = "admin/recovery_email.txt"
    subject_template_name = "admin/recovery_subject.txt"
    success_url = reverse_lazy("password_reset_done")

    def form_valid(self, form):
        if not within_budget(client_ip(self.request)):
            return HttpResponseRedirect(self.get_success_url())
        return super().form_valid(form)


class ResetConflict(Exception):
    """The account changed during the reset."""


class SingleUsePasswordForm(SetPasswordForm):
    def save(self, commit=True):
        if not commit:
            raise ValueError("Recovery requires a committed password change")
        user = self.user
        old_password = user.password
        user.set_password(self.cleaned_data["new_password1"])
        # Enforce unique delivery identity in the same statement as the write.
        users = get_user_model().objects
        duplicates = users.filter(email__iexact=user.email).exclude(pk=user.pk)
        changed = users.filter(
            ~Exists(duplicates),
            pk=user.pk, password=old_password, email=user.email,
            last_login=user.last_login, is_active=True, is_staff=True, is_superuser=True,
        ).exclude(email="").update(password=user.password)
        if changed != 1:
            raise ResetConflict()
        return user


class AdministratorConfirmView(PasswordResetConfirmView):
    form_class = SingleUsePasswordForm
    template_name = "admin/recovery_confirm.html"

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except ResetConflict:
            form.add_error(None, "This recovery link is no longer valid.")
            return self.form_invalid(form)

    def get_user(self, uidb64):
        user = super().get_user(uidb64)
        if eligible(user) and user.email and get_user_model().objects.filter(
                email__iexact=user.email).count() == 1:
            return user
        return None


urlpatterns = [
    path("workbench/recovery/", public_view(AdministratorResetView.as_view()), name="password_reset"),
    path("workbench/recovery/done/", public_view(PasswordResetDoneView.as_view(
        template_name="admin/recovery_done.html")), name="password_reset_done"),
    path("workbench/recovery/confirm/<uidb64>/<token>/", public_view(
        AdministratorConfirmView.as_view()), name="password_reset_confirm"),
    path("workbench/recovery/complete/", public_view(PasswordResetCompleteView.as_view(
        template_name="admin/recovery_complete.html")), name="password_reset_complete"),
]
