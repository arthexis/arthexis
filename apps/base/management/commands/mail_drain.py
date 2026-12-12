from django.core.management.base import BaseCommand
from apps.base.models import MailMessage
from arthexis.mail_provider import drain_one


class Command(BaseCommand):
    help = "Process up to ten queued ordinary messages; never replay uncertain sends."

    def handle(self, *args, **kwargs):
        ids = list(MailMessage.objects.filter(state="pending").order_by("pk").values_list("pk", flat=True)[:10])
        accepted = sum(drain_one(pk) for pk in ids)
        self.stdout.write(f"Mail accepted by relay: {accepted}")
