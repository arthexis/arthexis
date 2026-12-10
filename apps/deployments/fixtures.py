"""Closed fictional inventory/catalog and probe contracts. No Ansible invocation."""

from dataclasses import dataclass
from uuid import UUID

from apps.configuration.codec import ConfigurationError, canonical_json, digest, loads
from apps.demand.change_fixtures import _sha, _stamp

PROVIDER = "gway-deployment-fixture-v1"
TARGETS = ("fixture-canary", "fixture-secondary", "fixture-prohibited")
# Entries refer only to fictional registered repository IDs; no actual nodes.
_CATALOG = {
    "fixture-service": (11, "fixture/service.yml", True, False),
    "fixture-remote": (12, "fixture/remote.yml", True, True),
    "fixture-agentops": (13, "fixture/agentops.yml", True, True),
    "fixture-unsupported": (11, "fixture/unsupported.yml", False, False),
}


def catalog(key):
    if type(key) is not str or key not in _CATALOG:
        raise ConfigurationError("Unknown fixture catalog entry.")
    repository, playbook, check_mode, singleton = _CATALOG[key]
    entry = {
        "provider": PROVIDER, "id": key, "version": 1, "repository_id": repository,
        "playbook": playbook, "check_mode": check_mode, "singleton": singleton,
        "capabilities": {"staging": True, "activation": True,
                         "runtime_probe": True, "runtime_required": True},
    }
    return {**entry, "digest": digest(entry)}


def variables(value):
    canonical_json(value)
    if type(value) is not dict or value.keys() != {"profile"} or value["profile"] not in ("standard", "minimal"):
        raise ConfigurationError("Only the fixture profile variable is supported.")
    return {"profile": value["profile"]}


def shape(value, keys):
    if type(value) is not dict or value.keys() != set(keys.split()):
        raise ConfigurationError("Invalid fixture evidence shape.")


def validate(kind, payload):
    canonical_json(payload)
    if kind == "inventory":
        shape(payload, "catalog observed_at targets")
        entry = catalog(payload["catalog"])
        targets = payload["targets"]
        if type(targets) is not list or len(targets) != len(TARGETS):
            raise ConfigurationError("Complete bounded fixture inventory required.")
        seen = set()
        for target in targets:
            shape(target, "id identity ownership component")
            if (type(target["id"]) is not str or target["id"] not in TARGETS
                    or target["id"] in seen or target["identity"] != "identity:" + target["id"]
                    or target["ownership"] not in ("local", "foreign", "unknown", "prohibited")
                    or target["component"] not in ("managed", "absent", "foreign", "unknown")):
                raise ConfigurationError("Invalid fixture target evidence.")
            if target["id"] == "fixture-prohibited" and target["ownership"] != "prohibited":
                raise ConfigurationError("Prohibited fixture target cannot be admitted.")
            seen.add(target["id"])
        return entry, "", _stamp(payload["observed_at"])
    if kind != "probe":
        raise ConfigurationError("Unknown fixture observation kind.")
    shape(payload, "catalog target identity observed_at source_revision staged_revision activated_revision installation_state runtime_state evidence errors")
    entry = catalog(payload["catalog"])
    target = payload["target"]
    if type(target) is not str or target not in TARGETS or payload["identity"] != "identity:" + target:
        raise ConfigurationError("Invalid fixture probe identity.")
    for key in ("source_revision", "staged_revision", "activated_revision"):
        if payload[key] is not None:
            _sha(payload[key])
    installation, runtime = payload["installation_state"], payload["runtime_state"]
    if installation not in ("unknown", "unavailable", "staged", "activated") or runtime not in ("unknown", "healthy", "unhealthy"):
        raise ConfigurationError("Invalid fixture state.")
    evidence, errors = payload["evidence"], payload["errors"]
    if (type(evidence) is not list or len(evidence) > 5
            or any(type(item) is not str or item not in ("source", "staging", "activation", "runtime", "absence") for item in evidence)
            or len(set(evidence)) != len(evidence)
            or type(errors) is not list or len(errors) > 4
            or any(type(item) is not str or item not in ("inaccessible", "inconclusive", "conflict", "not-probed") for item in errors)):
        raise ConfigurationError("Only sanitized fixture evidence codes are accepted.")
    for key, code in (("source_revision", "source"), ("staged_revision", "staging"), ("activated_revision", "activation")):
        if (payload[key] is not None) != (code in evidence):
            raise ConfigurationError("Revision requires independent evidence.")
    if (installation == "activated") != (payload["activated_revision"] is not None):
        raise ConfigurationError("Activation evidence inconsistent.")
    if installation == "staged" and payload["staged_revision"] is None:
        raise ConfigurationError("Staging evidence missing.")
    if installation in ("unknown", "unavailable") and payload["staged_revision"] is not None:
        raise ConfigurationError("Installation evidence inconsistent.")
    if (installation == "unavailable") != ("absence" in evidence):
        raise ConfigurationError("Absence requires independent evidence.")
    if (runtime != "unknown") != ("runtime" in evidence):
        raise ConfigurationError("Runtime requires independent evidence.")
    if installation == "unavailable" and runtime != "unknown":
        raise ConfigurationError("Absent installation cannot assert runtime.")
    if errors and (installation != "unknown" or runtime != "unknown"):
        raise ConfigurationError("Inconclusive fixture probe cannot assert current state.")
    return entry, target, _stamp(payload["observed_at"])


@dataclass(frozen=True)
class FixtureDocument:
    """Trusted source-owned read-only fixture; not an external authenticated source."""

    delivery_id: UUID
    kind: str
    document: str

    def read(self):
        if type(self.delivery_id) is not UUID:
            raise ConfigurationError("Exact delivery UUID required.")
        payload = loads(self.document)
        entry, target, stamp = validate(self.kind, payload)
        return payload, entry, target, stamp
