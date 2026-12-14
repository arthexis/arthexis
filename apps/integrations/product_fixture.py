"""Opt-in in-process product fixture; no listener, manifest or live registration."""

from apps.configuration.codec import ConfigurationError
from apps.demand import product_approval, product_operations

from .operations import operation_catalog
from .provider import FixtureProvider


class ProductFixtureProvider(FixtureProvider):
    """Reuse the existing trusted principal, epoch and namespace admission."""

    operations = product_operations.OPERATIONS
    capability = "product"

    def _admission_operation(self):
        return "mcp.fixture." + self.capability

    def _product_contracts(self):
        contracts = []
        for op in self.operations:
            contract = op.declaration()
            schema = contract["input_schema"]
            if op.write:
                schema["properties"]["approval_id"] = product_operations.ID.copy()
                schema["required"].append("approval_id")
            contract["availability"] = "explicit_unregistered_" + self.capability + "_fixture"
            contract["principal"] = "bound_fixture_owner"
            contract["coverage"] = "shared_service"
            contract["precondition"] = "current_owner_epoch_namespace_and_exact_approval" if op.write else "current_owner_epoch_and_namespace"
            contracts.append(contract)
        return contracts

    def _declarations(self):
        declarations = super()._declarations()
        for contract in self._product_contracts():
            declarations.append({
                "name": contract["id"], "description": contract["permission"] + " (local fixture only)",
                "inputSchema": contract["input_schema"], "outputSchema": contract["result_schema"],
                "annotations": {"readOnlyHint": contract["effect"] != "local_write", "destructiveHint": False,
                                "idempotentHint": True, "openWorldHint": False},
            })
        return declarations

    def _dispatch(self, actor, name, args):
        if name == "arthexis_operation_catalog":
            if type(args) is not dict or args:
                raise ConfigurationError("Invalid catalog arguments.")
            return operation_catalog(extra=self._product_contracts())
        if type(name) is str and name in {op.name for op in self.operations}:
            if type(args) is not dict:
                raise ConfigurationError("Invalid product tool arguments.")
            op = product_operations._BY_NAME[name]
            values = dict(args)
            approval_id = values.pop("approval_id", None) if op.write else None
            return product_approval.execute(actor=actor, operation=name, arguments=values,
                                            approval_id=approval_id)
        return super()._dispatch(actor, name, args)


class StrategicFixtureProvider(ProductFixtureProvider):
    """Explicit strategy capability group, no live registration or product mutation."""

    operations = product_operations.STRATEGIC_OPERATIONS
    capability = "strategy"


class DependencyFixtureProvider(ProductFixtureProvider):
    """Explicit dependency capability group; no live provider registration."""

    operations = product_operations.DEPENDENCY_OPERATIONS
    capability = "dependency"


class PortfolioFixtureProvider(ProductFixtureProvider):
    """Explicit advisory portfolio capability; never registered as a live provider."""

    operations = product_operations.PORTFOLIO_OPERATIONS
    capability = "portfolio"


class PortfolioCensusFixtureProvider(ProductFixtureProvider):
    """Explicit fixture census capability; no provider crawling."""

    operations = product_operations.CENSUS_OPERATIONS
    capability = "portfolio_census"


class PortfolioScopeFixtureProvider(ProductFixtureProvider):
    """Explicit read-only portfolio scope capability."""

    operations = product_operations.SCOPE_OPERATIONS
    capability = "portfolio_scope"


class FeedbackFixtureProvider(ProductFixtureProvider):
    """Owner-only feedback operations, explicitly constructed and never registered live."""

    operations = product_operations.FEEDBACK_OPERATIONS
    capability = "feedback"

class EnergyFixtureProvider(ProductFixtureProvider):
    """Explicit local purchase fixture; never a live payment adapter."""
    operations = product_operations.ENERGY_OPERATIONS
    capability = "energy"
