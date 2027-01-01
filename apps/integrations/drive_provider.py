"""Owner-bound Arthexis provider over the fixed GWay relay."""
import re
import json

from django.core.exceptions import PermissionDenied

from apps.configuration.codec import ConfigurationError
from apps.integrations import annual_tools
from apps.demand import drive_operations, financial_relay, product_operations, webhook_lifecycle
from apps.demand.product_operations import _validate
from apps.demand.product_results import obj, ID, HASH, STRING, BOOLEAN, nullable
from apps.governance import operator_sessions
from apps.governance.models import ExternalAccount
from apps.governance.services import _atomic, _lock_owner, local_operation
from apps.workflows import observation_refresh


FINANCIAL_REVIEW = drive_operations.Operation(
    "arthexis_financial_evidence_review", financial_relay.review,
    obj(source_request_id={"type": "string", "maxLength": 32},
        document_json={"type": "string", "maxLength": financial_relay.MAX_DOCUMENT}),
    obj(version=ID, provenance=STRING, claimed_source_node=STRING,
        source_request_id=STRING, source_digest=HASH, owner_epoch=ID,
        owner_namespace=STRING, provider=STRING, company_id=ID, kind=STRING,
        observed_at=ID, record_count={"type": "integer", "minimum": 0, "maximum": 5},
        origin_verified=BOOLEAN, completeness_verified=BOOLEAN,
        outstanding_payables_cents=nullable(ID), settled_unspent_cash_cents=nullable(ID),
        spending_authorized=BOOLEAN, digest=HASH),
    "portfolio.financial_relay.review",
)
FINANCIAL_VERIFY = drive_operations.Operation(
    "arthexis_financial_evidence_verify", financial_relay.verify_gateway_receipt,
    obj(source_request_id={"type": "string", "maxLength": 32}),
    FINANCIAL_REVIEW.outputs, "portfolio.financial_relay.verify", True,
)
OBSERVATION_PLAN = drive_operations.Operation(
    "arthexis_observation_plan", observation_refresh.candidate, obj(execution_id=ID),
    obj(plan=nullable(obj(execution_id=ID, expected_tail=HASH, node=STRING, task_id=STRING,
                          repository=STRING, operation=STRING, timeout_seconds=ID))),
    "workflow.external.preview",
)
OBSERVATION_REFRESH = drive_operations.Operation(
    "arthexis_observation_refresh", observation_refresh.accept_gateway_receipt, obj(execution_id=ID),
    obj(outcome=STRING, execution_id=ID, sequence=nullable(ID), digest=nullable(HASH),
        replayed=BOOLEAN, provider_authority=BOOLEAN),
    "workflow.external.import", True,
)
OBSERVATION_INTERNAL = obj(execution_id=ID, expected_tail=HASH,
                           receipt_json={"type": "string", "maxLength": observation_refresh.MAX_REPLY_BYTES})

WEBHOOK_RESULT = obj(repository=STRING, repository_id=ID, command_id=nullable(STRING),
    action=nullable(STRING), state=STRING, code=STRING, hook_id=nullable(ID),
    enrolled=BOOLEAN, delivery_verified=BOOLEAN, observed_at=nullable(STRING),
    delivery_id=nullable(STRING), verified_at=nullable(STRING))
WEBHOOK_OPERATIONS = tuple(drive_operations.Operation(
    "arthexis_webhook_"+action, getattr(webhook_lifecycle, action),
    obj(repository={"type": "string", "maxLength": 109}), WEBHOOK_RESULT,
    "webhook."+action, action != "status") for action in webhook_lifecycle.ACTIONS)
WEBHOOK_BY_NAME = {op.name: op for op in WEBHOOK_OPERATIONS}
DEPENDENCY_BY_NAME = {op.name: op for op in product_operations.DEPENDENCY_OPERATIONS}
BROWSER_AUTHENTICATE = drive_operations.Operation(
    "arthexis_browser_authenticate", operator_sessions.approve,
    obj(challenge_id=drive_operations.UUID_TEXT), obj(approved=BOOLEAN),
    "operator.browser.approve", True,
)
LIVE_OPERATIONS = (*drive_operations.OPERATIONS, FINANCIAL_REVIEW, FINANCIAL_VERIFY,
                   *product_operations.DEPENDENCY_OPERATIONS, *WEBHOOK_OPERATIONS,
                   OBSERVATION_PLAN, OBSERVATION_REFRESH, BROWSER_AUTHENTICATE)
LIVE_BY_NAME = {op.name: op for op in LIVE_OPERATIONS}


def declarations():
    """Discover static tools without accessing owner data."""
    annual = annual_tools.active()
    return [{
        "name": op.name, "description": op.permission,
        "inputSchema": op.declaration()["input_schema"],
        "outputSchema": op.declaration()["result_schema"],
        "annotations": {"readOnlyHint": not op.write, "destructiveHint": False,
                        "idempotentHint": not (op.write and op.name in annual
                                              and annual is annual_tools.BY_NAME),
                        "openWorldHint": False},
    } for op in (*annual.values(), *LIVE_OPERATIONS)]


def invoke(*, principal, scope, name, arguments):
    """Resolve a relay-supplied subject using the existing owner association.

    Trust the fixed GWay ingress, not caller arguments. This is not isolation
    from already-authorized node shell operators.
    """
    if (type(principal) is not str or not re.fullmatch(r"[0-9a-f]{24}", principal)
            or scope not in ("read", "execute")):
        raise PermissionDenied("Verified GWay admission required.")
    annual = annual_tools.active()
    if type(name) is not str or (name not in LIVE_BY_NAME and name not in annual):
        raise ConfigurationError("Unknown Arthexis operation.")
    op = annual.get(name) or LIVE_BY_NAME[name]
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
        with operator_sessions.operator_context(binding, "mcp"):
            with local_operation(actor=state.owner, operation="mcp.drive", resource="integration"):
                if name in annual:
                    _validate(arguments, op.inputs)
                    context = {"state": state}
                    if annual is annual_tools.HISTORICAL_BY_NAME:
                        if binding is None:
                            raise PermissionDenied("Enrolled operator required.")
                        context["binding"] = binding
                    result = op.handler(**context, **arguments)
                    _validate(result, op.outputs)
                    return result
                return _dispatch(state, account, name, arguments)


def _dispatch(state, account, name, arguments):
    if name == BROWSER_AUTHENTICATE.name:
        _validate(arguments, BROWSER_AUTHENTICATE.inputs)
        result = operator_sessions.approve(account=account, **arguments)
        _validate(result, BROWSER_AUTHENTICATE.outputs)
        return result
    if name == FINANCIAL_REVIEW.name:
        _validate(arguments, FINANCIAL_REVIEW.inputs)
        result = financial_relay.review(actor=state.owner, **arguments)
        _validate(result, FINANCIAL_REVIEW.outputs)
        return result
    if name == FINANCIAL_VERIFY.name:
        # Public callers supply only the request ID. The authenticated
        # Watchtower gateway inserts the resolved observation in transit.
        _validate(arguments, FINANCIAL_REVIEW.inputs)
        result = financial_relay.verify_gateway_receipt(actor=state.owner, **arguments)
        _validate(result, FINANCIAL_VERIFY.outputs)
        return result
    if name == OBSERVATION_PLAN.name:
        _validate(arguments, OBSERVATION_PLAN.inputs)
        result = {"plan": observation_refresh.candidate(actor=state.owner, **arguments)}
        _validate(result, OBSERVATION_PLAN.outputs)
        return result
    if name == OBSERVATION_REFRESH.name:
        # Public input is only execution_id. The fixed gateway supplies
        # independently read evidence; the pinned owner wire attests it.
        _validate(arguments, OBSERVATION_INTERNAL)
        try:
            receipt = json.loads(arguments["receipt_json"])
        except (ValueError, RecursionError) as exc:
            raise ConfigurationError("Invalid observation receipt.") from exc
        result = observation_refresh.accept_gateway_receipt(
            actor=state.owner, execution_id=arguments["execution_id"],
            expected_tail=arguments["expected_tail"], receipt=receipt)
        result = {"outcome": "recorded", **result}
        _validate(result, OBSERVATION_REFRESH.outputs)
        return result
    if name in WEBHOOK_BY_NAME:
        op = WEBHOOK_BY_NAME[name]
        _validate(arguments, op.inputs)
        result = op.handler(actor=state.owner, **arguments)
        _validate(result, op.outputs)
        return result
    if name in DEPENDENCY_BY_NAME:
        return product_operations.call(actor=state.owner, operation=name, arguments=arguments)
    return drive_operations.call(actor=state.owner, operation=name, arguments=arguments)


class DriveProvider:
    """Fixed line-oriented MCP adapter; identity never comes from requests."""
    def __init__(self, principal, scope):
        self.principal = principal
        self.scope = scope
        self.initialized = False

    def handle(self, request):
        from apps.configuration.codec import canonical_json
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
                          "serverInfo": {"name": "arthexis-drive", "version": "1"}}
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
