"""Opt-in in-process product fixture; no listener, manifest or live registration."""

from apps.configuration.codec import ConfigurationError
from apps.demand import product_approval, product_operations

from .provider import FixtureProvider


class ProductFixtureProvider(FixtureProvider):
    """Reuse the existing trusted principal, epoch and namespace admission."""

    def _admission_operation(self):
        return "mcp.fixture.product"

    def _declarations(self):
        declarations = super()._declarations()
        for op in product_operations.OPERATIONS:
            contract = op.declaration()
            schema = contract["input_schema"]
            if op.write:
                schema["properties"]["approval_id"] = product_operations.ID.copy()
                schema["required"].append("approval_id")
            declarations.append({
                "name": op.name, "description": op.permission + " (local fixture only)",
                "inputSchema": schema, "outputSchema": contract["result_schema"],
                "annotations": {"readOnlyHint": not op.write, "destructiveHint": False,
                                "idempotentHint": True, "openWorldHint": False},
            })
        return declarations

    def _dispatch(self, actor, name, args):
        if type(name) is str and name in product_operations._BY_NAME:
            if type(args) is not dict:
                raise ConfigurationError("Invalid product tool arguments.")
            op = product_operations._BY_NAME[name]
            values = dict(args)
            approval_id = values.pop("approval_id", None) if op.write else None
            return product_approval.execute(actor=actor, operation=name, arguments=values,
                                            approval_id=approval_id)
        return super()._dispatch(actor, name, args)
