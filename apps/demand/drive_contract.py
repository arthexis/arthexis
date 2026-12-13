"""Pure v1 contract for an interactive Drive in Chat handoff and checkpoint.

No persistence, admission, execution, acceptance, provider calls or chat status
inference. The eventual domain service must obtain pins from authoritative rows
under governance, reserve capacity, and persist command receipts transactionally.
"""
import re
from uuid import UUID

from apps.configuration.codec import ConfigurationError, digest

VERSION = 1
MAX_ID = 2**53 - 1
MAX_REVISION = 2**31 - 1
DRIVE_FIELDS = frozenset({
    "schema_version", "drive_id", "attempt_id", "product_revision_id",
    "story_revision_id", "workflow_instance_id", "workflow_version",
    "workflow_step", "baseline_digest", "gate_set_digest", "policy_digest",
    "owner_epoch", "expires_at",
})
PIN_FIELDS = DRIVE_FIELDS - {"schema_version", "drive_id", "attempt_id", "expires_at"}
CHECKPOINT_FIELDS = frozenset({
    "schema_version", "command_id", "handoff_digest", "summary", "blockers",
    "criterion_observations", "evidence_refs", "next_action", "decision_summary",
})
EVIDENCE_KINDS = frozenset({
    "pull_observation", "package_decision", "transition", "simulation",
    "strategic_acceptance", "execution_observation", "artifact",
})
NEXT_ACTIONS = frozenset({"continue", "inspect", "redirect", "advance", "stop"})
OBSERVATIONS = frozenset({"improved", "unchanged", "regressed", "unknown"})


def _fields(value, expected):
    if type(value) is not dict or value.keys() != expected:
        raise ConfigurationError("Invalid drive contract fields.")
    return value


def _integer(value, maximum=MAX_ID, minimum=1):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ConfigurationError("Invalid drive integer.")
    return value


def _uuid(value):
    if type(value) is not str or len(value) != 36:
        raise ConfigurationError("Canonical UUID required.")
    try:
        parsed = UUID(value)
    except ValueError as exc:
        raise ConfigurationError("Canonical UUID required.") from exc
    if str(parsed) != value or parsed.int == 0:
        raise ConfigurationError("Canonical nonzero UUID required.")
    return value


def _digest(value):
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ConfigurationError("Canonical SHA-256 digest required.")
    return value


def _text(value, maximum, *, optional=False):
    if (type(value) is not str or len(value) > maximum
            or value != value.strip() or (not optional and not value)
            or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        raise ConfigurationError("Invalid bounded drive text.")
    return value


def _choice(value, choices):
    if type(value) is not str or value not in choices:
        raise ConfigurationError("Invalid drive contract choice.")
    return value


def _list(value, maximum):
    if type(value) is not list or len(value) > maximum:
        raise ConfigurationError("Bounded drive list required.")
    return value


def _version(value):
    if type(value) is not int or value != VERSION:
        raise ConfigurationError("Unsupported drive contract version.")


def _pins(value):
    _fields(value, PIN_FIELDS)
    result = dict(value)
    for field in ("product_revision_id", "story_revision_id", "workflow_instance_id", "owner_epoch"):
        _integer(result[field])
    _integer(result["workflow_version"], MAX_REVISION)
    step = result["workflow_step"]
    if type(step) is not str or re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", step) is None:
        raise ConfigurationError("Invalid workflow step.")
    for field in ("baseline_digest", "gate_set_digest", "policy_digest"):
        _digest(result[field])
    return result


def handoff(document):
    """Validate a detached, revision-pinned handoff; not a grant or live status."""
    _fields(document, DRIVE_FIELDS)
    _version(document["schema_version"])
    pins = _pins({key: document[key] for key in PIN_FIELDS})
    result = {
        "schema_version": VERSION,
        "drive_id": _uuid(document["drive_id"]),
        "attempt_id": _uuid(document["attempt_id"]),
        "expires_at": _integer(document["expires_at"]),
        **pins,
    }
    return {"document": result, "digest": digest(result), "state": "prepared"}


def launch_prompt(document):
    """A non-secret locator; actual context must be fetched after admission."""
    normalized = handoff(document)
    value = normalized["document"]
    return (
        f"Drive in Chat: resume Arthexis drive {value['drive_id']}, "
        f"attempt {value['attempt_id']}. Handoff digest {normalized['digest']}. "
        "Retrieve the current task and context through Arthexis MCP. "
        "Complete one bounded step only within separately established authority, "
        "and record a checkpoint before ending the turn. "
        "If authority is absent or the handoff is stale, inspect rather than execute."
    )


def checkpoint(document, report, *, current_pins, now, criterion_count):
    """Validate a model-reported checkpoint against server-supplied current pins.

    The result is deliberately unverified. Native evidence must be resolved and
    evaluated separately; even an 'advance' recommendation is not a transition.
    A future storage service must enforce command idempotence and one checkpoint
    per attempt under the same transaction as governance and current-pin checks.
    """
    prepared = handoff(document)
    _integer(now)
    _integer(criterion_count, maximum=64, minimum=0)
    if now >= prepared["document"]["expires_at"]:
        raise ConfigurationError("Drive handoff expired.")
    if _pins(current_pins) != {key: prepared["document"][key] for key in PIN_FIELDS}:
        raise ConfigurationError("Drive pins changed; refresh before continuing.")
    _fields(report, CHECKPOINT_FIELDS)
    _version(report["schema_version"])
    if _digest(report["handoff_digest"]) != prepared["digest"]:
        raise ConfigurationError("Checkpoint does not match the handoff.")
    blockers = [_text(item, 240) for item in _list(report["blockers"], 16)]
    if len(set(blockers)) != len(blockers):
        raise ConfigurationError("Duplicate blocker.")
    observations = []
    seen = set()
    for item in _list(report["criterion_observations"], 64):
        _fields(item, {"criterion_index", "observation", "summary"})
        index = _integer(item["criterion_index"], maximum=criterion_count - 1, minimum=0)
        if index in seen:
            raise ConfigurationError("Duplicate criterion observation.")
        seen.add(index)
        observations.append({
            "criterion_index": index,
            "observation": _choice(item["observation"], OBSERVATIONS),
            "summary": _text(item["summary"], 240),
        })
    evidence = []
    seen = set()
    for item in _list(report["evidence_refs"], 32):
        _fields(item, {"kind", "id"})
        kind = _choice(item["kind"], EVIDENCE_KINDS)
        ref_id = _integer(item["id"])
        if (kind, ref_id) in seen:
            raise ConfigurationError("Duplicate evidence reference.")
        seen.add((kind, ref_id))
        evidence.append({"kind": kind, "id": ref_id})
    next_action = _choice(report["next_action"], NEXT_ACTIONS)
    if blockers and next_action in {"continue", "advance"}:
        raise ConfigurationError("Blocked drive requires intervention.")
    result = {
        "schema_version": VERSION,
        "command_id": _uuid(report["command_id"]),
        "handoff_digest": prepared["digest"],
        "summary": _text(report["summary"], 1000),
        "decision_summary": _text(report["decision_summary"], 1000, optional=True),
        "blockers": blockers,
        "criterion_observations": observations,
        "evidence_refs": evidence,
        "next_action": next_action,
    }
    return {
        "report": result,
        "digest": digest(result),
        "verification": "unverified",
        "acceptance": "not_evaluated",
        "state": "blocked" if blockers else "awaiting_review" if next_action in {"inspect", "redirect", "advance", "stop"} else "awaiting_continuation",
    }
