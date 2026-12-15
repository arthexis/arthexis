"""Closed fixture contracts; never resolve actual destinations or providers."""

from apps.configuration.codec import ConfigurationError, digest
from apps.demand.change_fixtures import _sha, _stamp
from apps.demand.contracts import positive

DEPLOYMENT_PROVIDER = "gway-deployment-fixture-v1"
DEPLOYMENT_ACTIONS = ("fixture.gway.deploy", "fixture.gway.rollback")
DEPLOYMENT_PARAMETERS = (
    ("plan_id", "integer"), ("decision_id", "integer"), ("plan_digest", "string"),
    ("destination", "string"), ("revision", "string"), ("route", "string"), ("binding_digest", "string"),
)

ACTIONS = {
    "fixture.github.dispatch": "github-dispatch-fixture-v1",
    "fixture.agentops.submit": "agentops-dispatch-fixture-v1",
    **{action: DEPLOYMENT_PROVIDER for action in DEPLOYMENT_ACTIONS},
}
DESTINATIONS = {
    "fixture-canary": (DEPLOYMENT_PROVIDER, "gway-approved-fixture", True),
    "fixture-secondary": (DEPLOYMENT_PROVIDER, "gway-approved-fixture", True),
    "fixture-prohibited": (DEPLOYMENT_PROVIDER, "gway-approved-fixture", False),
    "fixture-github-runner": ("github-dispatch-fixture-v1", "native", True),
    "fixture-github-denied": ("github-dispatch-fixture-v1", "native", False),
    "fixture-agentops-coordinated": ("agentops-dispatch-fixture-v1", "watchtower-coordinated", True),
    "fixture-agentops-owner": ("agentops-dispatch-fixture-v1", "node-owner", True),
    "fixture-agentops-denied": ("agentops-dispatch-fixture-v1", "node-owner", False),
}
PARAMETERS = (
    ("package_id", "integer"), ("issue_id", "integer"), ("pull_id", "integer"),
    ("repository_id", "integer"), ("external_issue_id", "integer"),
    ("issue_number", "integer"), ("external_pull_id", "integer"),
    ("head", "string"), ("base", "string"), ("frozen_utc", "string"),
    ("destination", "string"), ("evidence_digest", "string"),
)


AGENTOPS_PROVIDER = ACTIONS["fixture.agentops.submit"]
AGENTOPS_PARAMETERS = (*PARAMETERS, ("execution_mode", "string"))


def require_automatic_mode(value):
    """Select the managed execution mechanism, never grant authority."""
    if type(value) is not str or value != "automatic":
        raise ConfigurationError("AgentOps execution_mode must be automatic.")
    return value


def destination_policy(provider, destination):
    policy = DESTINATIONS.get(destination) if type(destination) is str else None
    if policy is None or policy[0] != provider:
        raise ConfigurationError("Unknown fixture destination.")
    return policy[1], policy[2]


def validate(provider, inputs):
    if provider == AGENTOPS_PROVIDER and "execution_mode" in inputs:
        require_automatic_mode(inputs["execution_mode"])
    if provider == DEPLOYMENT_PROVIDER:
        positive(inputs["plan_id"])
        if type(inputs["decision_id"]) is not int or not 0 <= inputs["decision_id"] <= 2**53 - 1:
            raise ConfigurationError("Invalid deployment decision ID.")
        _sha(inputs["revision"])
        for key in ("plan_digest", "binding_digest"):
            if len(inputs[key]) != 64 or any(c not in "0123456789abcdef" for c in inputs[key]):
                raise ConfigurationError("Invalid deployment digest.")
        if inputs["route"] != "gway-approved-route-fixture-v1":
            raise ConfigurationError("Only the fixture route is supported.")
        destination_policy(provider, inputs["destination"])
        return inputs
    for key, kind in PARAMETERS:
        if kind == "integer":
            positive(inputs[key])
    for key in ("head", "base"):
        _sha(inputs[key])
    _stamp(inputs["frozen_utc"])
    fingerprint = inputs["evidence_digest"]
    if type(fingerprint) is not str or len(fingerprint) != 64 or any(c not in "0123456789abcdef" for c in fingerprint):
        raise ConfigurationError("Invalid dispatch evidence digest.")
    destination_policy(provider, inputs["destination"])
    return inputs


def identity(provider, inputs):
    """Independent provider deduplication, not an Arthexis command UUID."""
    if provider == DEPLOYMENT_PROVIDER:
        fields = ("plan_digest", "destination", "revision")
    elif provider == ACTIONS["fixture.agentops.submit"]:
        fields = ("repository_id", "external_issue_id", "issue_number", "frozen_utc", "destination")
    else:
        fields = ("repository_id", "external_pull_id", "head", "base", "frozen_utc", "destination")
    return digest({"provider": provider, "identity": {key: inputs[key] for key in fields}})
