"""Selected provider, durable queue and content-free recovery receipts."""
from datetime import timedelta

from django.core.mail.backends.base import BaseEmailBackend
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.base.models import MailProvider, MailMessage, MailDelivery
from arthexis import gway_mail
from apps.governance.services import local_operation


def selected():
    return MailProvider.objects.filter(enabled=True).order_by("priority", "pk").first()


def configure(*, actor, name, sender, enabled=False, priority=None):
    with local_operation(actor=actor, operation="mail.provider.configure", resource="mail"):
        defaults = {
            "kind": "gway", "sender": sender, "profile": "default",
            "enabled": enabled,
        }
        # Omission keeps the current ordering or uses the model default on creation.
        if priority is not None:
            if type(priority) is not int or not 0 <= priority <= 10000:
                raise ValidationError("Invalid mail provider priority.")
            defaults["priority"] = priority
        provider, _ = MailProvider.objects.update_or_create(name=name, defaults=defaults)
        provider.full_clean()
        return provider


def available():
    provider = selected()
    return bool(provider and provider.kind == "gway" and gway_mail.configured())


def attempt(delivery, recipient, subject, body, expires_at):
    state = "uncertain"
    try:
        result = gway_mail.submit({
            "schema": 1, "request_id": delivery.request_id.hex,
            "purpose": delivery.purpose, "recipient": recipient,
            "subject": subject, "body": body, "expires_at": int(expires_at.timestamp()),
        })
        if result == {"request_id": delivery.request_id.hex, "state": "accepted"}:
            state = "accepted"
    except Exception:
        pass
    MailDelivery.objects.filter(pk=delivery.pk, state="attempting").update(
        state=state, updated_at=timezone.now())
    return state


def recovery_send(recipient, subject, body):
    provider = selected()
    if not provider or provider.kind != "gway" or not gway_mail.configured():
        return False
    delivery = MailDelivery.objects.create(provider=provider, purpose="recovery")
    return attempt(delivery, recipient, subject, body,
                   timezone.now() + timedelta(minutes=25)) == "accepted"


def enqueue(message):
    provider = selected()
    if not provider or provider.kind != "gway":
        raise ValidationError("No GWay mail provider enabled.")
    if (len(message.to) != 1 or message.cc or message.bcc or message.attachments
            or getattr(message, "alternatives", None) or message.extra_headers
            or message.reply_to or message.from_email != provider.sender):
        raise ValidationError("Unsupported outbound message shape.")
    row = MailMessage(provider=provider, recipient=message.to[0],
                      subject=message.subject, body=message.body,
                      expires_at=timezone.now()+timedelta(minutes=25))
    if not row.body or len(row.body.encode("utf-8")) > 65536:
        raise ValidationError("Invalid outbound message body.")
    row.full_clean()
    with transaction.atomic():
        if MailMessage.objects.filter(state="pending").count() >= 200:
            raise ValidationError("Outbound mail queue is full.")
        row.save()
    return row


def drain_one(pk):
    with transaction.atomic():
        row = MailMessage.objects.filter(pk=pk, state="pending").first()
        if not row:
            return False
        if row.expires_at <= timezone.now():
            MailMessage.objects.filter(pk=pk, state="pending").update(state="expired", body="")
            return False
        if not row.provider.enabled or row.provider.kind != "gway" or not gway_mail.configured():
            return False
        if not MailMessage.objects.filter(pk=pk, state="pending").update(state="attempting"):
            return False
        delivery = MailDelivery.objects.create(provider=row.provider, message=row,
                                               purpose="notification", request_id=row.request_id)
    state = attempt(delivery, row.recipient, row.subject, row.body, row.expires_at)
    MailMessage.objects.filter(pk=pk, state="attempting").update(state=state, body="")
    return state == "accepted"


class GWayEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        count = 0
        for msg in email_messages:
            try:
                enqueue(msg)
                count += 1
            except ValidationError:
                if not self.fail_silently:
                    raise
        return count


def enqueue_recovery(user):
    """Web request path: database only, with no remote health or network call."""
    from apps.base.models import RecoveryMailRequest
    from arthexis.password_recovery import eligible
    provider = selected()
    if not provider or provider.kind != "gway" or not eligible(user):
        return False
    now = timezone.now()
    with transaction.atomic():
        RecoveryMailRequest.objects.filter(user=user, state="pending", expires_at__lte=now).update(
            state="expired")
        row, _ = RecoveryMailRequest.objects.get_or_create(user=user, state="pending", defaults={
            "provider": provider, "email": user.email, "expires_at": now + timedelta(minutes=25),
        })
        return row.email == user.email and row.provider_id == provider.pk


def drain_recovery(pk):
    """Worker only: validate current account and generate a fresh token at delivery."""
    from apps.base.models import RecoveryMailRequest
    from arthexis.password_recovery import eligible, send_recovery_link
    from django.contrib.auth import get_user_model
    with transaction.atomic():
        row = RecoveryMailRequest.objects.filter(pk=pk, state="pending").select_related("user").first()
        if not row:
            return False
        if row.expires_at <= timezone.now():
            RecoveryMailRequest.objects.filter(pk=pk, state="pending").update(state="expired")
            return False
        if (not eligible(row.user) or row.user.email != row.email
                or get_user_model().objects.filter(email__iexact=row.email).count() != 1):
            RecoveryMailRequest.objects.filter(pk=pk, state="pending").update(state="obsolete")
            return False
        provider = selected()
        if not provider or row.provider_id != provider.pk:
            RecoveryMailRequest.objects.filter(pk=pk, state="pending").update(state="obsolete")
            return False
        if not gway_mail.configured():
            return False
        if not RecoveryMailRequest.objects.filter(pk=pk, state="pending").update(state="attempting"):
            return False
    delivered = send_recovery_link(row.user)
    RecoveryMailRequest.objects.filter(pk=pk, state="attempting").update(
        state="accepted" if delivered else "uncertain")
    return delivered
