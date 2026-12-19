"""Versioned, closed fixture operation catalog (EH-04C).

Only registered handlers are callable. Catalog discovery is not authorization;
each handler still uses the same owner-admitted domain service as its manual
counterpart. No transport, provider or write capability is activated here.
"""

import hashlib
from copy import deepcopy
from dataclasses import dataclass

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.workflows import designer
from arthexis.workbench_inbox import CATEGORIES, MAX_ID, inbox
from arthexis.workbench_packages import packages, package_detail
from arthexis.workbench_workflows import SCOPES, workflows, workflow_detail
from arthexis.workbench_search import MAX_QUERY, search
from arthexis.workbench_infrastructure import SCOPES as INFRASTRUCTURE_SCOPES, infrastructure, deployment_detail

from .context import KINDS, check_context, export_context
from .skills import get_skill, skill_catalog

CATALOG_VERSION = 1
POSITIVE = {"type": "integer", "minimum": 1, "maximum": 2**53 - 1}


def _schema(properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


@dataclass(frozen=True)
class Operation:
    name: str
    description: str
    properties: dict
    permission: str
    manual_path: str | None
    handler: object

    def contract(self):
        return {
            "id": self.name,
            "description": self.description,
            "input_schema": _schema(deepcopy(self.properties)),
            "result_schema": {"type": "object"},
            "effect": "read_with_local_audit",
            "permission": self.permission,
            "principal": "bound_fixture_owner",
            "precondition": "current_owner_epoch_and_namespace",
            "revision_policy": "current_or_exact_requested_resource",
            "receipt_policy": "no_dispatch_receipt_local_governance_audit_only",
            "errors": ["invalid_or_unavailable", "authority_unavailable", "concurrent_change"],
            "manual_path": self.manual_path,
            "coverage": "shared_service" if self.manual_path else "manual_gap",
            "availability": "unregistered_fixture_only",
        }


def _skills(*, actor):
    return {"skills": skill_catalog()}


def _skill(*, actor, **args):
    return get_skill(**args)


# The additive native ReleaseTrain schemas exceed the previous static budget.
# Requests and result documents still use the ordinary codec limits.
CATALOG_MAX_NODES = 12288


def catalog_json(value):
    """Larger structural budget only for code-generated tool manifests."""
    return canonical_json(value, max_nodes=CATALOG_MAX_NODES)


def operation_catalog(*, extra=()):
    """Generate the manifest for an explicit closed fixture operation set."""
    operations = [operation.contract() for operation in _OPERATIONS] + list(extra)
    payload = {"schema_version": CATALOG_VERSION, "operations": operations,
               "complete": False, "live_provider": False}
    return {**payload, "digest": hashlib.sha256(catalog_json(payload).encode("utf-8")).hexdigest()}


def _catalog(*, actor):
    return operation_catalog()


_OPERATIONS = (
    Operation("arthexis_context_export", "Export redacted local context.",
              {"kind": {"type": "string", "enum": list(KINDS)}, "resource_id": POSITIVE},
              "context.export", "admin:context-export", export_context),
    Operation("arthexis_context_check", "Compare context with current local evidence.",
              {"envelope": {"type": "object"}}, "context.check", "admin:capability-inventory", check_context),
    Operation("arthexis_skill_list", "List reviewed versioned skill manifests.",
              {}, "mcp.fixture.read", "admin:capability-inventory", _skills),
    Operation("arthexis_skill_get", "Get an exact reviewed skill manifest.",
              {"key": {"type": "string", "maxLength": 80}, "version": POSITIVE},
              "mcp.fixture.read", "admin:capability-inventory", _skill),
    Operation("arthexis_workflow_describe", "Read the current workflow designer draft and layout.",
              {"definition_id": POSITIVE}, "designer.describe", "admin:workflow-designer", designer.describe),
    Operation("arthexis_workflow_diff", "Compare the current draft with an exact published revision.",
              {"definition_id": POSITIVE, "revision_number": POSITIVE},
              "designer.diff", "admin:workflow-designer", designer.semantic_diff),
    Operation("arthexis_operation_catalog", "Discover versioned fixture operation coverage and gaps.",
              {}, "mcp.fixture.read", "admin:capability-inventory", _catalog),
    Operation("arthexis_workbench_inbox", "List a bounded local work inbox category.",
              {"category": {"type": "string", "enum": list(CATEGORIES)},
               "after_id": {"type": "integer", "minimum": 0, "maximum": MAX_ID}},
              "workbench.inbox.read", "admin:workbench-inbox", inbox),
    Operation("arthexis_development_packages", "List bounded local development packages.",
              {"after_id": {"type": "integer", "minimum": 0, "maximum": MAX_ID}},
              "workbench.packages.list", "admin:workbench-packages", packages),
    Operation("arthexis_development_package_detail", "Read exact local package evidence.",
              {"package_id": POSITIVE}, "workbench.packages.detail",
              "admin:workbench-package-detail", package_detail),
    Operation("arthexis_workbench_workflows", "List bounded local workflow instances.",
              {"scope": {"type": "string", "enum": list(SCOPES)},
               "after_id": {"type": "integer", "minimum": 0, "maximum": MAX_ID}},
              "workflow.monitor", "admin:workbench-workflows", workflows),
    Operation("arthexis_workbench_workflow_detail", "Read verified local workflow diagram and history.",
              {"instance_id": POSITIVE}, "workflow.monitor", "admin:workflow-monitor", workflow_detail),
    Operation("arthexis_workbench_infrastructure", "List local node registry or simulated deployment plans.",
              {"scope": {"type": "string", "enum": list(INFRASTRUCTURE_SCOPES)},
               "after_id": {"type": "integer", "minimum": 0, "maximum": MAX_ID}},
              "workbench.infrastructure.list", "admin:workbench-infrastructure", infrastructure),
    Operation("arthexis_workbench_deployment_detail", "Read exact simulated deployment evidence.",
              {"plan_id": POSITIVE}, "workbench.infrastructure.detail",
              "admin:workbench-deployment-detail", deployment_detail),
    Operation("arthexis_workbench_search", "Search bounded local metadata and navigation destinations.",
              {"query": {"type": "string", "maxLength": MAX_QUERY}},
              "workbench.search", "admin:workbench-search", search),
)
_BY_NAME = {operation.name: operation for operation in _OPERATIONS}


def declarations():
    """Generate tool declarations from the same allowlist as dispatch."""
    return [
        {"name": operation.name, "description": operation.description,
         "inputSchema": _schema(deepcopy(operation.properties)),
         "annotations": {"readOnlyHint": True, "destructiveHint": False,
                         "idempotentHint": True, "openWorldHint": False}}
        for operation in _OPERATIONS
    ]


def _validate(args, properties):
    if type(args) is not dict or args.keys() != properties.keys():
        raise ConfigurationError("Invalid tool arguments.")
    canonical_json(args)
    for key, spec in properties.items():
        value = args[key]
        expected = {"integer": int, "string": str, "object": dict}[spec["type"]]
        if type(value) is not expected:
            raise ConfigurationError("Invalid tool argument type.")
        if "minimum" in spec and value < spec["minimum"]:
            raise ConfigurationError("Tool argument below minimum.")
        if "maximum" in spec and value > spec["maximum"]:
            raise ConfigurationError("Tool argument above maximum.")
        if "maxLength" in spec and len(value) > spec["maxLength"]:
            raise ConfigurationError("Tool argument too long.")
        if "enum" in spec and value not in spec["enum"]:
            raise ConfigurationError("Unknown tool argument value.")


def call(actor, name, args):
    """Dispatch only after the provider has checked its bound principal."""
    if type(name) is not str or name not in _BY_NAME:
        raise ConfigurationError("Unknown or unavailable operation.")
    operation = _BY_NAME[name]
    _validate(args, operation.properties)
    result = operation.handler(actor=actor, **args)
    if type(result) is not dict:
        raise ConfigurationError("Invalid tool result.")
    canonical_json(result)
    return result
