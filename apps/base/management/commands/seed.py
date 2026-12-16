from django.conf import settings
from django.core.management.base import BaseCommand
from arthexis.admin_provisioning import provision

from apps.base.models import SchemaGeneration


class Command(BaseCommand):
    help = "Ensures the Arthexis 2.0 schema-generation marker exists."

    def handle(self, *args, **options):
        SchemaGeneration.objects.update_or_create(generation=2)
        if settings.DEFAULT_ADMIN_EMAIL:
            _, created = provision("admin", settings.DEFAULT_ADMIN_EMAIL, initial_owner=True)
            if created:
                self.stdout.write("Administrator created; password setup required.")
        self.stdout.write(self.style.SUCCESS("Arthexis 2.0 foundation is ready."))
