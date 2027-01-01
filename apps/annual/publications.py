"""Closed publications contract. Preserve historical wire names."""
import re
from dataclasses import dataclass
from django.core.exceptions import PermissionDenied
from django.conf import settings

from apps.annual import bitacora_editor, editor, historical
from apps.base.codec import ConfigurationError
from apps.governance import operator_sessions
from apps.governance.models import ExternalAccount
from apps.governance.services import _atomic, _lock_owner, local_operation

ID = {"type": "integer", "minimum": 1, "maximum": 2**53 - 1}
NULL_ID = {**ID, "type": ["integer", "null"]}
BOOLEAN = {"type": "boolean"}
HASH = {"type": "string", "maxLength": 64}


def obj(**properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def array(items, maximum=200):
    return {"type": "array", "items": items, "maxItems": maximum}


def nullable(schema):
    return {**schema, "type": [schema["type"], "null"]}


UUID_TEXT = {"type": "string", "format": "uuid", "maxLength": 36}


def text(maximum):
    return {"type": "string", "maxLength": maximum}


def choice(values):
    return {"type": "string", "enum": sorted(values)}


@dataclass(frozen=True)
class Operation:
    name: str
    handler: object
    inputs: dict
    outputs: dict
    permission: str
    write: bool = False

def _validate(value, schema):
    kinds = schema["type"]
    if isinstance(kinds, str):
        kinds = [kinds]
    if value is None and "null" in kinds:
        return
    types = {"integer": int, "string": str, "object": dict, "array": list, "null": type(None), "boolean": bool}
    if not any(type(value) is types[kind] for kind in kinds):
        raise ConfigurationError("Invalid publication argument type.")
    if (("minimum" in schema and value < schema["minimum"])
            or ("maximum" in schema and value > schema["maximum"])):
        raise ConfigurationError("Product operation integer out of range.")
    if "maxLength" in schema and len(value) > schema["maxLength"]:
        raise ConfigurationError("Product operation string too long.")
    if "enum" in schema and value not in schema["enum"]:
        raise ConfigurationError("Unsupported publication value.")
    if "properties" in schema:
        properties = schema["properties"]
        if not set(schema.get("required", properties)) <= value.keys() <= properties.keys():
            raise ConfigurationError("Invalid publication object fields.")
        for key in value:
            _validate(value[key], properties[key])
    if "items" in schema:
        if not schema.get("minItems", 0) <= len(value) <= schema["maxItems"]:
            raise ConfigurationError("Invalid publication array size.")
        for item in value:
            _validate(item, schema["items"])


COUNT = {**ID, "minimum": 0, "maximum": 2147483646}
KIND = choice(("historical", "fiction", "alternative"))
INFO = obj(kind=KIND, article=ID, version=ID, published=COUNT, campaign=NULL_ID, original_revision=NULL_ID)
COPY = obj(title=text(180), body=text(6000), place=text(160), category=text(100),
           provenance=text(400), sources=array(text(1000), 16),
           polarity=choice(editor.POLARITY_CODES))
COPY["required"].remove("polarity")


def tool(fn, inputs, outputs, write=False):
    return Operation("arthexis_drive_annual_" + fn.__name__, fn, inputs, outputs,
                     "annual." + fn.__name__, write)


RECEIPT = obj(command_id=UUID_TEXT, request_digest=HASH, receipt=ID,
              operation=choice(("draft", "publish")), day=text(10),
              article=ID, version=ID, revision=ID, published=COUNT)
HISTORICAL_COPY = obj(**{**COPY["properties"], "sources": {**COPY["properties"]["sources"], "minItems": 1}})
HISTORICAL_COPY["required"].remove("polarity")
BITACORA_COPY = obj(title=text(180), summary=text(6000), published=BOOLEAN,
    start=text(10), end=text(10), precision=choice(("day", "month", "year", "range")),
    place=text(160), source=text(1000), evidence=text(400), context=BOOLEAN,
    revisions=array(ID, 16))
BITACORA_COPY["required"] = ["title", "summary", "published"]
BITACORA_TARGET = dict(bitacora=text(80), entry=text(100))
BITACORA_READ = obj(**BITACORA_TARGET, copy=nullable(BITACORA_COPY), expected=HASH)
BITACORA_RECEIPT = obj(**BITACORA_TARGET, command_id=UUID_TEXT, receipt=ID, expected=HASH, published=BOOLEAN)
HISTORICAL = (
    tool(historical.index, obj(day=text(10)), obj(articles=array(INFO, 1000))),
    tool(historical.read, obj(day=text(10), article=ID, version=ID),
         obj(day=text(10), article=ID, version=ID, kind=choice(("historical",)),
             revision=ID, review=text(400), review_digest=HASH, **COPY["properties"])),
    tool(historical.draft, obj(command_id=UUID_TEXT, day=text(10), article=NULL_ID,
                               expected=COUNT, copy=HISTORICAL_COPY), RECEIPT, True),
    tool(historical.publish, obj(command_id=UUID_TEXT, day=text(10), article=ID, expected=ID,
                                 review_digest=HASH, review=text(400),
                                 destination=choice(("historical",))), RECEIPT, True),
)
BITACORA_OPERATIONS = (
    tool(bitacora_editor.bitacora_read, obj(**BITACORA_TARGET), BITACORA_READ),
    tool(bitacora_editor.bitacora_edit, obj(**BITACORA_TARGET, command_id=UUID_TEXT,
         expected=HASH, copy=BITACORA_COPY, review=text(400)), BITACORA_RECEIPT, True),
)
HISTORICAL_BY_NAME = {op.name: op for op in (*HISTORICAL, *BITACORA_OPERATIONS)}


def declarations():
    if settings.ANNUAL_MCP_PROFILE != "historical":
        return []
    return [{"name": op.name, "description": op.permission,
             "inputSchema": op.inputs, "outputSchema": op.outputs,
             "annotations": {"readOnlyHint": not op.write, "destructiveHint": False,
                             "idempotentHint": True, "openWorldHint": False}}
            for op in HISTORICAL_BY_NAME.values()]


def invoke(*, principal, scope, name, arguments):
    """Resolve a relay-supplied subject using the existing owner association.

    Trust the fixed GWay ingress, not caller arguments. This is not isolation
    from already-authorized node shell operators.
    """
    if (type(principal) is not str or not re.fullmatch(r"[0-9a-f]{24}", principal)
            or scope not in ("read", "execute")):
        raise PermissionDenied("Verified GWay admission required.")
    if settings.ANNUAL_MCP_PROFILE != "historical" or type(name) is not str or name not in HISTORICAL_BY_NAME:
        raise ConfigurationError("Unknown publication.")
    op = HISTORICAL_BY_NAME[name]
    if op.write and scope != "execute":
        raise PermissionDenied("Execute scope required.")
    with _atomic():
        state = _lock_owner()
        if state is None:
            raise PermissionDenied("Owner unavailable.")
        account = ExternalAccount.objects.filter(
            owner_epoch=state.epoch, provider="gway-remote", subject=principal,
            revoked_at__isnull=True,
        ).first()
        if account is None:
            raise PermissionDenied("GWay account not associated.")
        binding = operator_sessions.binding_for_account(account, state)
        if binding is None:
            raise PermissionDenied("Enrolled operator required.")
        with operator_sessions.operator_context(binding, "mcp"):
            with local_operation(actor=state.owner, operation=op.permission, resource="annual"):
                _validate(arguments, op.inputs)
                result = op.handler(state=state, binding=binding, **arguments)
                _validate(result, op.outputs)
                return result


class PublicationProvider:
    """Fixed line-oriented MCP adapter; identity never comes from requests."""
    def __init__(self, principal, scope):
        self.principal = principal
        self.scope = scope
        self.initialized = False

    def handle(self, request):
        from apps.base.codec import canonical_json
        from apps.governance.services import GovernanceConflict

        request_id = None
        try:
            canonical_json(request)
            if (type(request) is not dict or request.get("jsonrpc") != "2.0"
                    or request.keys() - {"jsonrpc", "id", "method", "params"}):
                raise ConfigurationError("Invalid request.")
            if "id" not in request:
                return None
            request_id = request["id"]
            if type(request_id) not in (int, str):
                request_id = None
                raise ConfigurationError("Invalid request identity.")
            method, params = request.get("method"), request.get("params", {})
            if type(params) is not dict:
                raise ConfigurationError("Invalid parameters.")
            if method == "initialize" and not self.initialized:
                self.initialized = True
                result = {"protocolVersion": "2025-03-26", "capabilities": {"tools": {}},
                          "serverInfo": {"name": "arthexis-publications", "version": "1"}}
            elif self.initialized and method == "tools/list" and not params:
                result = {"tools": declarations()}
            elif self.initialized and method == "ping" and not params:
                result = {}
            elif self.initialized and method == "tools/call" and set(params) == {"name", "arguments"}:
                value = invoke(principal=self.principal, scope=self.scope, name=params["name"],
                               arguments=params["arguments"])
                result = {"content": [{"type": "text", "text": canonical_json(value)}],
                          "structuredContent": value, "isError": False}
            else:
                raise ConfigurationError("Invalid method or parameters.")
            return {"jsonrpc": "2.0", "id": request_id, "result": result}
        except PermissionDenied:
            code, message = -32001, "Authority unavailable."
        except GovernanceConflict:
            code, message = -32002, "Concurrent state change."
        except ConfigurationError:
            code, message = -32602, "Invalid or unavailable operation."
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}
