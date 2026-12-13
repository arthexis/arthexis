"""Fixed stdio entrypoint for the unregistered Drive provider candidate."""
import os
import sys

from django.core.management.base import BaseCommand

from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.integrations.drive_provider import DriveProvider


class Command(BaseCommand):
    help = "Serve the candidate fixed Drive MCP provider over stdio."
    requires_system_checks = []

    def handle(self, *args, **options):
        provider = DriveProvider(os.environ.get("GWAY_PROVIDER_PRINCIPAL"),
                                 os.environ.get("GWAY_PROVIDER_SCOPE"))
        while True:
            line = sys.stdin.buffer.readline(65537)
            if not line or len(line) > 65536 or not line.endswith(b"\n"):
                return
            try:
                response = provider.handle(loads(line.decode("utf-8")))
            except (ConfigurationError, UnicodeError):
                response = {"jsonrpc": "2.0", "id": None, "error": {
                    "code": -32700, "message": "Invalid request."}}
            if response is not None:
                self.stdout.write(canonical_json(response))
                self.stdout.flush()
