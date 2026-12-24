"""Local owner-governed configuration; no endpoint or secret parameters."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from arthexis.mail_provider import configure, available


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--owner-id", type=int, required=True)
        parser.add_argument("--name", default="bastion")
        parser.add_argument("--sender", required=True)
        parser.add_argument("--priority", type=int,
                            help="0 to 10000. Omit to keep the current priority (100 for new providers).")
        parser.add_argument("--enable", action="store_true")
        parser.add_argument("--confirm-local-operator", action="store_true")

    def handle(self, *args, **opts):
        if not opts["confirm_local_operator"]:
            raise CommandError("Local operator confirmation required.")
        priority = opts["priority"]
        if priority is not None and not 0 <= priority <= 10000:
            raise CommandError("Priority must be between 0 and 10000.")
        actor = get_user_model().objects.get(pk=opts["owner_id"])
        p = configure(actor=actor, name=opts["name"], sender=opts["sender"], enabled=opts["enable"],
                      priority=priority)
        self.stdout.write(f"Provider {p.name}: enabled={p.enabled}; configured={available()}")
