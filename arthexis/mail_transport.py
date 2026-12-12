"""Reusable, authenticated TLS mail transport; deployment-independent settings."""
from django.conf import settings
from django.core.mail.backends.smtp import EmailBackend


def mail_ready():
    return bool((settings.EMAIL_TRANSPORT_ENABLED or settings.RECOVERY_EMAIL_ENABLED)
                and settings.EMAIL_HOST and settings.EMAIL_HOST_USER
                and settings.EMAIL_HOST_PASSWORD and settings.DEFAULT_FROM_EMAIL
                and (settings.EMAIL_USE_TLS != settings.EMAIL_USE_SSL))


class ConfiguredSMTPBackend(EmailBackend):
    def open(self):
        if not mail_ready():
            if self.fail_silently:
                return None
            raise RuntimeError("Application mail transport is not configured.")
        return super().open()
