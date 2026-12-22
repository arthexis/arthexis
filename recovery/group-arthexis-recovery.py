"""Required arthexis-recovery bindings and private replay invariants."""


def validate(r, row, deps):
    r.fields(row, ("local", "app", "local_refs", "app_refs", "payloads"))
    r.sha(row["local"])
    r.sha(row["app"])
    for key in ("local_refs", "app_refs", "payloads"):
        r.hashes(row[key])
    for refs in (row["local_refs"], row["app_refs"]):
        r.require(all(row["payloads"].get(key) == sha for key, sha in refs.items()))


def build_authorities():
    members = {
        "arthexis-local": ("arthexis", "sqlite"),
        "arthexis-app": ("arthexis", "sqlite"),
        "arthexis-state": ("arthexis", "owner-contract"),
    }
    return "arthexis-recovery", members, ('system-rebuild',), validate


def measure_references(local_refs, app_refs, streams):
    """Verify payloads referenced by two independently measured restored databases."""
    import hashlib
    import re

    required = {}
    for refs in (local_refs, app_refs):
        if type(refs) is not dict or len(refs) > 100000:
            raise ValueError("invalid reference set")
        for key, pin in refs.items():
            if (type(key) is not str or not re.fullmatch("[0-9a-f]{64}", key)
                    or type(pin) is not str or not re.fullmatch("[0-9a-f]{64}", pin)
                    or required.setdefault(key, pin) != pin):
                raise ValueError("invalid or conflicting reference")
    if len(required) > 100000:
        raise ValueError("too many references")
    measured = {}
    for key, stream in streams:
        if type(key) is not str or key not in required or key in measured:
            raise ValueError("unexpected payload")
        digest = hashlib.sha256()
        while True:
            chunk = stream.read(1024 * 1024)
            if type(chunk) is not bytes:
                raise ValueError("invalid payload stream")
            if not chunk:
                break
            digest.update(chunk)
        measured[key] = digest.hexdigest()
    if measured != required:
        raise ValueError("missing or changed payload")
    return measured


def verify_roundtrip(rules, captured, restored):
    """Check normalized evidence only. No migration or database import."""
    for row in (captured, restored):
        validate(rules, row, {})
        rules.require(row["payloads"].keys() == row["local_refs"].keys() | row["app_refs"].keys())
    rules.require(captured == restored)
