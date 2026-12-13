"""Explicit in-process Drive fixture; not live ChatGPT admission or dispatch."""
from apps.configuration.codec import ConfigurationError
from apps.demand import drive_operations

from .operations import operation_catalog
from .provider import FixtureProvider


class DriveFixtureProvider(FixtureProvider):
    """Use the existing trusted owner/epoch/namespace fixture boundary."""

    def _admission_operation(self):
        return "mcp.fixture.drive"

    def _declarations(self):
        return super()._declarations() + [
            {"name": op.name, "description": op.permission + " (local Drive fixture only)",
             "inputSchema": op.declaration()["input_schema"],
             "outputSchema": op.declaration()["result_schema"],
             "annotations": {"readOnlyHint": not op.write, "destructiveHint": False,
                             "idempotentHint": True, "openWorldHint": False}}
            for op in drive_operations.OPERATIONS
        ]

    def _dispatch(self, actor, name, args):
        if name == "arthexis_operation_catalog":
            if type(args) is not dict or args:
                raise ConfigurationError("Invalid catalog arguments.")
            return operation_catalog(extra=[op.declaration() for op in drive_operations.OPERATIONS])
        if type(name) is str and name in drive_operations.BY_NAME:
            return drive_operations.call(actor=actor, operation=name, arguments=args)
        return super()._dispatch(actor, name, args)
