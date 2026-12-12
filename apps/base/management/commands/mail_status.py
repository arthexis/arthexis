"""Inspect mail readiness without exposing credentials or sending a message."""
from django.core.mail import get_connection
from django.core.management.base import BaseCommand, CommandError
from arthexis.mail_transport import mail_ready


class Command(BaseCommand):
    help = "Report whether authenticated TLS email is configured; optionally verify connection."

    def add_arguments(self, parser):
        parser.add_argument("--connect", action="store_true")

    def handle(self, *args, **options):
        if not mail_ready():
            self.stdout.write("Mail transport: not configured")
            if options["connect"]:
                raise CommandError("Mail transport unavailable.")
            return
        if options["connect"]:
            try:
                with get_connection(fail_silently=False):
                    pass
            except Exception:
                raise CommandError("Mail transport connection failed.") from None
            self.stdout.write("Mail transport: authenticated TLS connection verified")
        else:
            self.stdout.write("Mail transport: configured (connection not tested)")
