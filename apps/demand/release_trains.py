"""Frozen release packages; no external effects or authorization grants."""

import re
from uuid import UUID

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.governance.services import GovernanceConflict, local_operation
from django.utils import timezone

from . import github_work
from .change_fixtures import _sha, _stamp
from .models import PullRequest, ReleaseTrain, ReleaseTrainInspection, Repository, RepositoryRetirement
from .products import _int, _key

REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
MAX_COMPONENTS = 32


def _shape(value, fields):
    if type(value) is not dict or set(value) != set(fields.split()):
        raise ConfigurationError("Invalid release train document.")


def _repo(value):
    if type(value) is not str or len(value) > 200 or not REPO.fullmatch(value) or any(
            x in (".", "..") for x in value.split("/")):
        raise ConfigurationError("Invalid repository identity.")
    return value


def manifest(document):
    """Canonicalize a bounded DAG with immutable full source identities."""
    canonical_json(document)
    _shape(document, "schema key issue components transition")
    if type(document["schema"]) is not int or document["schema"] not in (1, 2):
        raise ConfigurationError("Unknown manifest schema.")
    _key(document["key"])
    _shape(document["issue"], "repository number")
    _repo(document["issue"]["repository"])
    _int(document["issue"]["number"])
    note = document["transition"]
    if type(note) is not str or len(note) > 2000:
        raise ConfigurationError("Invalid transition note.")
    rows = document["components"]
    if type(rows) is not list or not 1 <= len(rows) <= MAX_COMPONENTS:
        raise ConfigurationError("Invalid component count.")
    items, identities = {}, set()
    for row in rows:
        fields = "key repository repository_id pull_id number head base depends_on"
        _shape(row, fields + (" activation_targets" if document["schema"] == 2 else ""))
        if document["schema"] == 2:
            targets = row["activation_targets"]
            if (type(targets) is not list or len(targets) > 8
                    or any(type(t) is not str or not re.fullmatch(r"[a-z][a-z0-9-]{1,63}", t) for t in targets)
                    or len(set(targets)) != len(targets)):
                raise ConfigurationError("Invalid activation target scope.")
            row = {**row, "activation_targets": sorted(targets)}
        key = _key(row["key"])
        _repo(row["repository"])
        _int(row["repository_id"])
        _int(row["pull_id"])
        _int(row["number"])
        _sha(row["head"])
        _sha(row["base"])
        identity = (row["repository_id"], row["number"])
        if key in items or identity in identities or any(x["pull_id"] == row["pull_id"] for x in items.values()):
            raise ConfigurationError("Duplicate component or pull.")
        identities.add(identity)
        deps = row["depends_on"]
        if type(deps) is not list or len(deps) > MAX_COMPONENTS:
            raise ConfigurationError("Invalid dependency list.")
        seen = {}
        for dep in deps:
            _shape(dep, "key requires")
            target = _key(dep["key"])
            if target in seen or dep["requires"] not in ("merge", "activation"):
                raise ConfigurationError("Invalid dependency.")
            seen[target] = dep
        items[key] = {**row, "depends_on": [seen[k] for k in sorted(seen)]}
    remaining, order = set(items), []
    while remaining:
        ready = sorted(k for k in remaining if all(d["key"] in order for d in items[k]["depends_on"]))
        if not ready:
            raise ConfigurationError("Cyclic or unknown dependency.")
        order.extend(ready)
        remaining.difference_update(ready)
    if document["schema"] == 2 and any(
            dep["requires"] == "activation" and not items[dep["key"]]["activation_targets"]
            for row in items.values() for dep in row["depends_on"]):
        raise ConfigurationError("Activation dependency requires explicit provider targets.")
    return {**document, "components": [items[k] for k in order]}


def _repository(row):
    repo = Repository.objects.filter(provider=github_work.PROVIDER, external_id=row["repository_id"],
                                     name=row["repository"]).first()
    if repo is None or repo.status == "retired" or RepositoryRetirement.objects.filter(repository=repo).exists():
        raise ConfigurationError("Repository unavailable in live inventory.")
    return repo


def _train(key):
    _key(key)
    row = ReleaseTrain.objects.filter(key=key).first()
    if row is None or row.manifest != manifest(row.manifest) or row.manifest["key"] != key or digest(row.manifest) != row.digest:
        raise ConfigurationError("Unknown or invalid release train.")
    return row


def declare(*, actor, command_id, document):
    """Freeze the owner's manifest without asserting source or runtime readiness."""
    if type(command_id) is not UUID:
        raise ConfigurationError("Exact command UUID required.")
    document = manifest(document)
    fingerprint = digest(document)
    key = document["key"]
    with local_operation(actor=actor, operation="release.train.declare", resource=f"train:{key}") as auth:
        prior = ReleaseTrain.objects.filter(command_id=command_id).first()
        if prior:
            if (prior.digest, prior.actor_id, prior.owner_epoch) != (fingerprint, auth.actor_id, auth.owner_epoch):
                raise GovernanceConflict("Command identity conflict.")
            return prior
        if ReleaseTrain.objects.filter(key=key).exists():
            raise GovernanceConflict("Train already frozen.")
        for row in document["components"]:
            _repository(row)
        return ReleaseTrain.objects.create(key=key, command_id=command_id, manifest=document,
                                           digest=fingerprint, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)


def _check_names(values):
    """Preserve exact native check labels; reject ambiguous or unsafe strings."""
    if type(values) is not list or len(values) > 64:
        raise ConfigurationError("Invalid check list.")
    if any(type(name) is not str or not 1 <= len(name) <= 200
           or not name.isprintable() or not name.strip() for name in values):
        raise ConfigurationError("Invalid check name.")
    if len(set(values)) != len(values):
        raise ConfigurationError("Duplicate check name.")


def _ci_evidence(rows, components):
    """Validate bounded owner-imported check observations, not native admission."""
    canonical_json(rows)
    if type(rows) is not list or len(rows) > len(components):
        raise ConfigurationError("Invalid check evidence batch.")
    found = {}
    for row in rows:
        _shape(row, "key head base captured_at complete checks required_checks")
        key = _key(row["key"])
        if key not in components or key in found:
            raise ConfigurationError("Unknown or duplicate evidence component.")
        for field in ("head", "base"):
            _sha(row[field])
        stamp = _stamp(row["captured_at"])
        if stamp > timezone.now() or type(row["complete"]) is not bool:
            raise ConfigurationError("Invalid check capture.")
        _check_names(row["required_checks"])
        checks = row["checks"]
        if type(checks) is not list or len(checks) > 64:
            raise ConfigurationError("Invalid checks.")
        names, ids = set(), set()
        for check in checks:
            _shape(check, "id name head conclusion")
            _int(check["id"])
            _check_names([check["name"]])
            _sha(check["head"])
            if check["id"] in ids or check["name"] in names or check["conclusion"] not in (
                    "success", "failure", "pending", "cancelled", "skipped", "unknown"):
                raise ConfigurationError("Duplicate or invalid check.")
            names.add(check["name"])
            ids.add(check["id"])
        found[key] = {**row, "checks": sorted(checks, key=lambda c: c["name"]),
                      "required_checks": sorted(row["required_checks"])}
    return found


def _assessment(row, ci):
    result = {"key": row["key"], "source": "unknown", "ci": "unknown", "projection": None,
              "cache_digest": None, "cache_captured_at": None, "check_evidence": ci, "check_evidence_source": "owner_import" if ci else None, "blockers": []}
    try:
        repo = _repository(row)
        cache = github_work.require_current(repo)
        pull = PullRequest.objects.filter(repository=repo, external_id=row["pull_id"], number=row["number"]).first()
        projection = next((x for x in cache.pulls if x["id"] == row["pull_id"]), None)
        if (pull is None or pull.conflict or projection is None or pull.live_projection != projection
                or pull.live_observed_at != cache.captured_at):
            raise ConfigurationError("Pull projection unavailable.")
        result.update(projection=projection, cache_digest=cache.membership_digest,
                      cache_captured_at=cache.captured_at.isoformat())
        if projection["head"] != row["head"] or (
                projection["base"] != row["base"] and not (
                    projection["state"] == "merged" and projection.get("merge_commit"))):
            result["source"] = "revision_changed"
        else:
            result["source"] = projection["state"]
    except ConfigurationError:
        result["blockers"].append("refresh_catalog")
    if result["source"] not in ("open", "merged"):
        result["blockers"].append("source_not_current")
    if ci:
        checked = {c["name"]: c for c in ci["checks"]}
        if (ci["head"], ci["base"]) != (row["head"], row["base"]):
            result["ci"] = "revision_changed"
        elif timezone.now() - _stamp(ci["captured_at"]) > github_work.MAX_AGE:
            result["ci"] = "stale"
        elif (ci["complete"] and checked and all(c["head"] == row["head"] and c["conclusion"] == "success"
                  for c in checked.values()) and set(ci["required_checks"]).issubset(checked)):
            result["ci"] = "reported_green"
        else:
            result["ci"] = "incomplete_or_not_green"
    if result["ci"] != "reported_green":
        result["blockers"].append("exact_ci_evidence_required")
    return result


def inspect(*, actor, key, checks=None):
    """Persist a unique assessment; no result grants merge or deployment authority."""
    with local_operation(actor=actor, operation="release.train.inspect", resource=f"train:{_key(key)}") as auth:
        train = _train(key)
        if train.owner_epoch != auth.owner_epoch:
            raise GovernanceConflict("Historical owner epoch; declare a new train.")
        rows = train.manifest["components"]
        evidence = _ci_evidence([] if checks is None else checks, {r["key"]: r for r in rows})
        from . import repository_runtime
        result = {}
        for row in rows:
            state = _assessment(row, evidence.get(row["key"]))
            merged = (state["projection"] or {}).get("merge_commit") if state["source"] == "merged" else None
            proofs = repository_runtime.component_activation(row, merged, auth.owner_epoch)
            targets = row.get("activation_targets", [])
            state["activation_verified"] = bool(targets) and len(proofs) == len(targets)
            state["activation_evidence"] = proofs
            for dep in row["depends_on"]:
                if dep["requires"] == "activation":
                    if not result[dep["key"]]["activation_verified"]:
                        state["blockers"].append("activation_unverified:" + dep["key"])
                elif (result[dep["key"]]["source"] != "merged"
                      or not (result[dep["key"]]["projection"] or {}).get("merge_commit")):
                    state["blockers"].append("merge_unverified:" + dep["key"])
            result[row["key"]] = state
        entries = list(result.values())
        if train.manifest["schema"] == 1:
            for entry in entries:
                entry.pop("activation_verified")
                entry.pop("activation_evidence")
        source_green = all(x["source"] in ("open", "merged") and x["ci"] == "reported_green" for x in entries)
        document = {"schema": 1, "manifest_digest": train.digest, "components": entries,
                    "source_checks": "reported_green" if source_green else "unverified",
                    "rollout": "unverified", "execution_authorized": False,
                    "next_action": "refresh_or_review_evidence" if not source_green else "verify_native_admission_and_transition"}
        fingerprint = digest(document)
        prior = train.inspections.filter(owner_epoch=auth.owner_epoch, digest=fingerprint).first()
        return prior or ReleaseTrainInspection.objects.create(train=train, document=document, digest=fingerprint,
                    actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)


def describe(*, actor, key):
    """Return the frozen plan and last historical inspection; no freshness assertion."""
    with local_operation(actor=actor, operation="release.train.describe", resource=f"train:{_key(key)}"):
        train = _train(key)
        last = train.inspections.order_by("-pk").first()
        if last and digest(last.document) != last.digest:
            raise ConfigurationError("Inspection integrity mismatch.")
        return {"key": train.key, "manifest": train.manifest, "digest": train.digest,
                "owner_epoch": train.owner_epoch, "last_inspection": last.document if last else None,
                "inspection_digest": last.digest if last else None, "historical": True}
