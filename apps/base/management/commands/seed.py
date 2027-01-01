from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from arthexis.admin_provisioning import provision_seed_owner

from apps.base.models import SchemaGeneration


class Command(BaseCommand):
    help = "Ensures the Arthexis 4.0 schema-generation marker exists."

    def handle(self, *args, **options):
        SchemaGeneration.objects.update_or_create(generation=4)
        if settings.PUBLIC_WEB:
            call_command("seed_annual")
            call_command("seed_bitacoras")
        if settings.DEFAULT_ADMIN_EMAIL:
            _, created = provision_seed_owner(settings.DEFAULT_ADMIN_EMAIL)
            if created:
                self.stdout.write("Administrator created; password setup required.")
        self.stdout.write(self.style.SUCCESS("Arthexis 4.0 foundation is ready."))
