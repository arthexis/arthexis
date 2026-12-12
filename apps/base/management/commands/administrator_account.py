"""Explicit local operator-only provisioning and link delivery."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.base.models import AdministratorSetup
from arthexis.admin_provisioning import provision
from arthexis.password_recovery import delivery_ready, eligible, send_recovery_link


def deliver_pending(*, limit=20):
    if not delivery_ready():
        return "pending: mail transport not configured"
    sent = 0
    for setup in AdministratorSetup.objects.filter(state="pending").select_related("user").order_by("pk")[:limit]:
        user = setup.user
        if (not eligible(user) or user.email != setup.email or user.has_usable_password()
                or get_user_model().objects.filter(email__iexact=user.email).count() != 1):
            AdministratorSetup.objects.filter(pk=setup.pk, state="pending").update(
                state="obsolete", updated_at=timezone.now())
            continue
        # Claim before the SMTP call. Never automatically replay an interrupted
        # or uncertain external delivery.
        claimed = AdministratorSetup.objects.filter(pk=setup.pk, state="pending").update(
            state="attempting", updated_at=timezone.now())
        if not claimed:
            continue
        delivered = send_recovery_link(user)
        AdministratorSetup.objects.filter(pk=setup.pk, state="attempting").update(
            state="sent" if delivered else "uncertain", updated_at=timezone.now())
        sent += int(delivered)
    return f"Initial setup messages accepted: {sent}; uncertain messages require explicit reset"


class Command(BaseCommand):
    help = "Provision administrators or request recovery links; no password or token output."

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument("--provision", metavar="USERNAME")
        mode.add_argument("--reset", metavar="USERNAME")
        mode.add_argument("--deliver-pending", action="store_true")
        parser.add_argument("--email")
        parser.add_argument("--confirm-local-operator", action="store_true")

    def handle(self, *args, **options):
        if not options["confirm_local_operator"]:
            raise CommandError("Explicit local operator confirmation required.")
        if options["provision"]:
            if not options["email"]:
                raise CommandError("Registered email is required.")
            try:
                provision(options["provision"], options["email"])
            except ValidationError as exc:
                raise CommandError("Administrator provisioning denied.") from exc
        elif options["email"]:
            raise CommandError("Reset always uses the existing registered email.")
        if options["reset"]:
            user = get_user_model().objects.filter(username=options["reset"]).first()
            if not eligible(user):
                raise CommandError("Administrator recovery denied.")
            if not delivery_ready():
                raise CommandError("Mail transport not configured.")
            if settings.MAIL_PROVIDER_MODE == "gway":
                from arthexis.mail_provider import enqueue_recovery
                if not enqueue_recovery(user):
                    raise CommandError("Recovery request could not be queued.")
                self.stdout.write("Recovery queued; no password changed.")
                return
            if not send_recovery_link(user):
                raise CommandError("Delivery unconfirmed; no password changed.")
            self.stdout.write("Recovery message accepted; no password changed.")
            return
        if settings.MAIL_PROVIDER_MODE == "gway":
            self.stdout.write("Initial setup pending; isolated mail worker handles delivery.")
            return
        self.stdout.write(deliver_pending())
