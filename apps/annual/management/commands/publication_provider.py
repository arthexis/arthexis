"""Fixed stdio entrypoint for the unregistered Publication provider candidate."""
import os
import sys

from django.core.management.base import BaseCommand

from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.annual.publications import PublicationProvider


# The code-generated six-tool discovery manifest is larger than the fixture catalog.
# No request, caller data, or tool result uses this special structural budget.
PUBLICATION_CATALOG_MAX_NODES = 12288


def publication_catalog_json(value):
    return canonical_json(value, max_nodes=PUBLICATION_CATALOG_MAX_NODES)


def socket_result(request, response):
    """Represent a rejected typed tool call as an MCP tool error.

    Protocol/discovery errors still use JSON-RPC errors. Never claim that a
    transport interruption is a rejected command or retry it automatically.
    """
    if (type(request) is dict and request.get("method") == "tools/call"
            and type(response) is dict and "error" in response):
        error = response["error"]
        return {"jsonrpc": "2.0", "id": response["id"], "result": {
            "isError": True,
            "content": [{"type": "text", "text": canonical_json(error)}],
        }}
    return response


class Command(BaseCommand):
    help = "Serve the candidate fixed Publication MCP provider over stdio."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("--private-socket", action="store_true")

    def handle(self, *args, **options):
        if options["private_socket"]:
            from apps.annual.publication_socket import production_provider
            provider = production_provider(sys.stdin.buffer)
        else:
            provider = PublicationProvider(os.environ.get("GWAY_PROVIDER_PRINCIPAL"),
                                     os.environ.get("GWAY_PROVIDER_SCOPE"))
        while True:
            line = sys.stdin.buffer.readline(65537)
            if not line or len(line) > 65536 or not line.endswith(b"\n"):
                return
            request = None
            try:
                request = loads(line.decode("utf-8"))
                response = provider.handle(request)
                if options["private_socket"]:
                    response = socket_result(request, response)
            except (ConfigurationError, UnicodeError):
                response = {"jsonrpc": "2.0", "id": None, "error": {
                    "code": -32700, "message": "Invalid request."}}
            if response is not None:
                # Only the static, code-generated discovery catalog needs the
                # existing larger manifest budget. Keep all requests and tool
                # results under the ordinary canonical JSON limits.
                encode = (publication_catalog_json if type(request) is dict
                          and request.get("method") == "tools/list"
                          and "result" in response else canonical_json)
                self.stdout.write(encode(response))
                self.stdout.flush()
