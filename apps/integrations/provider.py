"""Unregistered MCP fixture adapter, not an HTTP/stdio service or identity verifier."""

from dataclasses import dataclass
from uuid import UUID

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied

from apps.configuration.codec import ConfigurationError, canonical_json
from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict, local_operation

from .context import KINDS, check_context, export_context
from .skills import get_skill, skill_catalog

PROTOCOL_VERSION = "2025-06-18"


@dataclass(frozen=True)
class FixturePrincipal:
    """Constructed out of band by the trusted fixture harness, never from JSON."""

    actor_id: int
    owner_epoch: int
    namespace: UUID


def _schema(properties, required):
    return {"type": "object", "properties": properties, "required": required,
            "additionalProperties": False}


def declarations():
    """Fixed MCP tool declarations; explicit read-only annotations."""
    specs = (
        ("arthexis_context_export", "Export redacted local context.", _schema({
            "kind": {"type": "string", "enum": list(KINDS)},
            "resource_id": {"type": "integer", "minimum": 1, "maximum": 2**53 - 1},
        }, ["kind", "resource_id"])),
        ("arthexis_context_check", "Compare a context envelope with current local evidence.", _schema({
            "envelope": {"type": "object"},
        }, ["envelope"])),
        ("arthexis_skill_list", "List reviewed versioned skill manifests.", _schema({}, [])),
        ("arthexis_skill_get", "Get an exact reviewed skill manifest.", _schema({
            "key": {"type": "string", "maxLength": 80},
            "version": {"type": "integer", "minimum": 1},
        }, ["key", "version"])),
    )
    return [{"name": name, "description": description, "inputSchema": schema,
             "annotations": {"readOnlyHint": True, "destructiveHint": False,
                             "idempotentHint": True, "openWorldHint": False}}
            for name, description, schema in specs]


def _call(actor, name, args):
    if type(args) is not dict:
        raise ConfigurationError("Invalid tool arguments.")
    if name == "arthexis_context_export" and args.keys() == {"kind", "resource_id"}:
        return export_context(actor=actor, **args)
    if name == "arthexis_context_check" and args.keys() == {"envelope"}:
        return check_context(actor=actor, **args)
    if name == "arthexis_skill_list" and not args:
        return {"skills": skill_catalog()}
    if name == "arthexis_skill_get" and args.keys() == {"key", "version"}:
        return get_skill(**args)
    raise ConfigurationError("Unknown or invalid read operation.")


def _error(request_id, code, message):
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


class FixtureProvider:
    """MCP message-level fixture with a fixed trusted identity for its lifetime.

    No transport is installed. No bearer is accepted. Future GWay integration
    must prove principal binding independently before exposing this adapter.
    """

    def __init__(self, principal):
        if type(principal) is not FixturePrincipal:
            raise PermissionDenied("Trusted fixture binding required.")
        self._principal = principal
        self._initialized = False
        self._negotiated = False

    def _actor(self):
        principal = self._principal
        if (
            type(principal.actor_id) is not int or not 1 <= principal.actor_id <= 2**53 - 1
            or type(principal.owner_epoch) is not int or not 1 <= principal.owner_epoch <= 2**53 - 1
            or type(principal.namespace) is not UUID
        ):
            raise PermissionDenied("Invalid fixture principal.")
        actor = get_user_model().objects.filter(pk=principal.actor_id, is_active=True).first()
        if actor is None:
            raise PermissionDenied("Fixture principal unavailable.")
        return actor

    def _declarations(self):
        return declarations()

    def _dispatch(self, actor, name, args):
        return _call(actor, name, args)

    def _admission_operation(self):
        return "mcp.fixture.read"

    def handle(self, request):
        """Process bounded JSON-RPC initialize, ping, tools/list and tools/call."""
        request_id = None
        try:
            canonical_json(request)
            if type(request) is not dict or request.keys() - {"jsonrpc", "id", "method", "params"}:
                raise ConfigurationError("Invalid request.")
            if request.get("jsonrpc") != "2.0" or type(request.get("method")) is not str:
                raise ConfigurationError("Invalid request.")
            if "id" in request:
                if type(request["id"]) not in (str, int):
                    raise ConfigurationError("Invalid request identity.")
                request_id = request["id"]
            method = request["method"]
            params = request.get("params", {})
            if type(params) is not dict:
                raise ConfigurationError("Invalid parameters.")
            notification = "id" not in request
            if notification and (method != "notifications/initialized" or params):
                return None  # notifications never perform domain operations
            actor = self._actor()
            with local_operation(actor=actor, operation=self._admission_operation(), resource="integration") as auth:
                state = OwnerState.objects.get(pk=1)
                if auth.owner_epoch != self._principal.owner_epoch or state.context_namespace != self._principal.namespace:
                    raise PermissionDenied("Fixture binding expired.")
                if notification:
                    if self._negotiated:
                        self._initialized = True
                    return None
                if method == "initialize":
                    if self._negotiated:
                        raise ConfigurationError("Fixture already negotiated.")
                    if params.keys() != {"protocolVersion", "capabilities", "clientInfo"} or (
                        type(params["protocolVersion"]) is not str
                        or type(params["capabilities"]) is not dict
                        or type(params["clientInfo"]) is not dict
                    ):
                        raise ConfigurationError("Invalid initialize request.")
                    result = {"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}},
                              "serverInfo": {"name": "arthexis-fixture", "version": "1"}}
                elif method == "ping" and not params:
                    result = {}
                elif not self._initialized:
                    raise ConfigurationError("Initialize the fixture first.")
                elif method == "tools/list" and not params:
                    result = {"tools": self._declarations()}
                elif method == "tools/call" and params.keys() == {"name", "arguments"}:
                    data = self._dispatch(actor, params["name"], params["arguments"])
                    result = {"content": [{"type": "text", "text": canonical_json(data)}],
                              "structuredContent": data, "isError": False}
                else:
                    return _error(request_id, -32601, "Method unavailable.")
            if method == "initialize":
                self._negotiated = True
            return {"jsonrpc": "2.0", "id": request_id, "result": result}
        except PermissionDenied:
            if type(request) is dict and "id" not in request:
                return None
            return _error(request_id, -32001, "Authority unavailable.")
        except GovernanceConflict:
            if type(request) is dict and "id" not in request:
                return None
            return _error(request_id, -32002, "Concurrent state change; refresh.")
        except ConfigurationError:
            if type(request) is dict and "id" not in request and request.get("jsonrpc") == "2.0" and type(request.get("method")) is str:
                return None
            return _error(request_id, -32602, "Invalid or unavailable context operation.")
