"""Closed fixture contracts; never resolve actual destinations or providers."""

from apps.configuration.codec import ConfigurationError, digest
from apps.demand.change_fixtures import _sha, _stamp
from apps.demand.contracts import positive

ACTIONS = {
    "fixture.github.dispatch": "github-dispatch-fixture-v1",
    "fixture.agentops.submit": "agentops-dispatch-fixture-v1",
}
DESTINATIONS = {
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


def destination_policy(provider, destination):
    policy = DESTINATIONS.get(destination) if type(destination) is str else None
    if policy is None or policy[0] != provider:
        raise ConfigurationError("Unknown fixture destination.")
    return policy[1], policy[2]


def validate(provider, inputs):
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
    if provider == ACTIONS["fixture.agentops.submit"]:
        fields = ("repository_id", "external_issue_id", "issue_number", "frozen_utc", "destination")
    else:
        fields = ("repository_id", "external_pull_id", "head", "base", "frozen_utc", "destination")
    return digest({"provider": provider, "identity": {key: inputs[key] for key in fields}})
