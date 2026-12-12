"""Bounded independent worker; never called by web, startup or deployment."""
from datetime import timedelta
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.base.models import AdministratorSetup, MailMessage, RecoveryMailRequest
from apps.base.management.commands.administrator_account import deliver_pending
from arthexis import gway_mail
from arthexis.mail_provider import available, drain_one, drain_recovery
from arthexis.password_recovery import delivery_ready


class Command(BaseCommand):
    help = "Process at most one mail intent; defer on unavailable relay."

    def handle(self, *args, **kwargs):
        if settings.MAIL_PROVIDER_MODE != "gway":
            return
        now = timezone.now()
        # The supervised worker never runs longer than 45 seconds. Expired
        # interrupted attempts are evidence, not permission to resend.
        MailMessage.objects.filter(state="attempting", expires_at__lte=now).update(state="uncertain", body="")
        RecoveryMailRequest.objects.filter(state="attempting", expires_at__lte=now).update(state="uncertain")
        AdministratorSetup.objects.filter(state="attempting", updated_at__lt=now-timedelta(minutes=2)).update(
            state="uncertain", updated_at=now)
        MailMessage.objects.filter(state="pending", expires_at__lte=now).update(state="expired", body="")
        RecoveryMailRequest.objects.filter(state="pending", expires_at__lte=now).update(state="expired")
        setup = delivery_ready() and AdministratorSetup.objects.filter(state="pending").exists()
        recovery = RecoveryMailRequest.objects.filter(state="pending").order_by("pk").first()
        message = MailMessage.objects.filter(state="pending").order_by("pk").first()
        if not (setup or recovery or message) or not available():
            return
        if not gway_mail.reachable():
            self.stdout.write("Mail relay unavailable; pending intents retained.")
            return
        if setup:
            self.stdout.write(deliver_pending(limit=1))
        elif recovery and delivery_ready():
            drain_recovery(recovery.pk)
        elif message:
            drain_one(message.pk)
