"""Closed, versioned fixture action contracts. No dynamic provider loading."""

from dataclasses import dataclass

from apps.configuration.codec import ConfigurationError, canonical_json
from apps.configuration.schema import scalar

from . import dispatch_contract


@dataclass(frozen=True)
class ActionSpec:
    name: str
    effect: str
    parameters: tuple[tuple[str, str], ...]
    provider: str = "fixture-v1"
    version: int = 1


_SPECS = (
    ActionSpec("fixture.inspect", "read", (("amount", "integer"),)),
    ActionSpec("fixture.apply", "write", (("amount", "integer"), ("succeed", "boolean"))),
    *(ActionSpec(name, "write", dispatch_contract.DEPLOYMENT_PARAMETERS
                 if provider == dispatch_contract.DEPLOYMENT_PROVIDER else dispatch_contract.PARAMETERS,
                 provider=provider)
      for name, provider in dispatch_contract.ACTIONS.items()),
    ActionSpec("fixture.agentops.submit", "write", dispatch_contract.AGENTOPS_PARAMETERS,
               provider=dispatch_contract.AGENTOPS_PROVIDER, version=2),
)


def catalog():
    """Immutable code-owned capabilities for future manual and MCP adapters."""
    return tuple({spec.name: spec for spec in _SPECS}.values())


def specification(name, version=None):
    if type(name) is not str or (version is not None and type(version) is not int):
        raise ConfigurationError("Invalid action reference.")
    for spec in (catalog() if version is None else _SPECS):
        if spec.name == name and (version is None or spec.version == version):
            return spec
    raise ConfigurationError("Action unavailable.")


def validate_inputs(spec, inputs):
    canonical_json(inputs)
    if type(inputs) is not dict or inputs.keys() != dict(spec.parameters).keys():
        raise ConfigurationError("Exact action parameters required.")
    result = {key: scalar(kind, inputs[key]) for key, kind in spec.parameters}
    if spec.provider in dispatch_contract.ACTIONS.values():
        return dispatch_contract.validate(spec.provider, result)
    if abs(result["amount"]) > 1000000:
        raise ConfigurationError("Fixture amount exceeds allowed bound.")
    return result


def expected_result(spec, inputs):
    """Deterministic fixture result, never evidence of a real provider effect."""
    inputs = validate_inputs(spec, inputs)
    if spec.provider != "fixture-v1":
        raise ConfigurationError("Dispatch fixture requires independent admission.")
    success = inputs.get("succeed", True)
    return {"status": "succeeded" if success else "failed",
            "result": {"amount": inputs["amount"]} if success else {}}
