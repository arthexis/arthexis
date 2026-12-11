"""In-process owner fixture only; no live registration or new credential boundary."""

from copy import deepcopy

from apps.configuration.codec import ConfigurationError
from apps.demand.product_operations import ID
from . import owner_approval, owner_operations
from .operations import operation_catalog
from .provider import FixtureProvider


def contracts():
    entries = []
    for op in owner_operations.OPERATIONS:
        contract = op.contract()
        if op.write:
            schema = contract["input_schema"]
            schema["properties"]["approval_id"] = deepcopy(ID)
            schema["required"].append("approval_id")
        entries.append(contract)
    return entries


class OwnerFixtureProvider(FixtureProvider):
    def _admission_operation(self):
        return "mcp.fixture.owner_operations"

    def _declarations(self):
        return super()._declarations() + [
            {"name": entry["id"], "description": entry["permission"] + " (local fixture only)",
             "inputSchema": entry["input_schema"], "outputSchema": entry["result_schema"],
             "annotations": {"readOnlyHint": entry["effect"] != "local_write",
                             "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}}
            for entry in contracts()
        ]

    def _dispatch(self, actor, name, args):
        if name == "arthexis_operation_catalog":
            if type(args) is not dict or args:
                raise ConfigurationError("Invalid catalog arguments.")
            return operation_catalog(extra=contracts())
        if type(name) is str and name in owner_operations.BY_NAME:
            if type(args) is not dict:
                raise ConfigurationError("Invalid owner arguments.")
            values = dict(args)
            approval_id = values.pop("approval_id", None) if owner_operations.BY_NAME[name].write else None
            return owner_approval.execute(actor=actor, operation=name, arguments=values, approval_id=approval_id)
        return super()._dispatch(actor, name, args)
