"""Contract tests; no provider or database access."""
from copy import deepcopy
from uuid import UUID

import pytest

from apps.configuration.codec import ConfigurationError
from apps.demand import drive_contract as drive


def uid(number):
    return str(UUID(int=number))


@pytest.fixture
def handoff():
    return {
        "schema_version": 1, "drive_id": uid(1), "attempt_id": uid(2),
        "product_revision_id": 3, "story_revision_id": 4,
        "workflow_instance_id": 5, "workflow_version": 6,
        "workflow_step": "implementation", "baseline_digest": "a" * 64,
        "gate_set_digest": "b" * 64, "policy_digest": "c" * 64,
        "owner_epoch": 7, "expires_at": 1000,
    }


def report(handoff):
    return {
        "schema_version": 1, "command_id": uid(8),
        "handoff_digest": drive.handoff(handoff)["digest"],
        "summary": "Regression test added.", "decision_summary": "",
        "blockers": [],
        "criterion_observations": [
            {"criterion_index": 0, "observation": "improved", "summary": "Test proposed."},
        ],
        "evidence_refs": [{"kind": "pull_observation", "id": 9}],
        "next_action": "continue",
    }


def pins(handoff):
    return {key: handoff[key] for key in drive.PIN_FIELDS}


def checkpoint(handoff, data=None, **kwargs):
    args = {"current_pins": pins(handoff), "now": 999, "criterion_count": 2}
    args.update(kwargs)
    return drive.checkpoint(handoff, report(handoff) if data is None else data, **args)


def test_deterministic_detached_handoff_and_non_secret_prompt(handoff):
    original = deepcopy(handoff)
    prepared = drive.handoff(handoff)
    assert prepared["state"] == "prepared"
    assert prepared == drive.handoff(dict(reversed(list(handoff.items()))))
    prompt = drive.launch_prompt(handoff)
    assert handoff["drive_id"] in prompt and handoff["attempt_id"] in prompt
    assert prepared["digest"] in prompt
    assert "separately established authority" in prompt
    assert handoff["baseline_digest"] not in prompt
    assert handoff["gate_set_digest"] not in prompt
    assert handoff["policy_digest"] not in prompt
    prepared["document"]["story_revision_id"] = 99
    assert handoff == original


def test_checkpoint_is_claim_not_acceptance_and_deterministic(handoff):
    data = report(handoff)
    saved = checkpoint(handoff, data)
    assert saved["state"] == "awaiting_continuation"
    assert saved["verification"] == "unverified"
    assert saved["acceptance"] == "not_evaluated"
    assert saved == checkpoint(handoff, deepcopy(data))
    data["evidence_refs"][0]["id"] = 99
    assert saved["report"]["evidence_refs"][0]["id"] == 9
    assert saved["digest"] != checkpoint(handoff, data)["digest"]


@pytest.mark.parametrize("field,replacement", [
    ("schema_version", True), ("drive_id", uid(0)), ("attempt_id", "not-a-uuid"),
    ("product_revision_id", True), ("story_revision_id", 0),
    ("workflow_instance_id", 2**53), ("workflow_version", 2**31),
    ("workflow_step", "shell command"), ("baseline_digest", "A" * 64),
    ("gate_set_digest", "a" * 63), ("policy_digest", None),
    ("owner_epoch", -1), ("expires_at", 0),
])
def test_reject_invalid_handoff(handoff, field, replacement):
    handoff[field] = replacement
    with pytest.raises(ConfigurationError):
        drive.handoff(handoff)


@pytest.mark.parametrize("field", sorted(drive.PIN_FIELDS))
def test_all_current_pins_fenced(handoff, field):
    current = pins(handoff)
    if field.endswith("digest"):
        current[field] = "d" * 64
    elif field == "workflow_step":
        current[field] = "review"
    else:
        current[field] += 1
    with pytest.raises(ConfigurationError, match="pins changed"):
        checkpoint(handoff, current_pins=current)


def test_expiry_exact_boundary_and_mismatched_attempt(handoff):
    with pytest.raises(ConfigurationError, match="expired"):
        checkpoint(handoff, now=1000)
    data = report(handoff)
    handoff["attempt_id"] = uid(99)
    with pytest.raises(ConfigurationError, match="does not match"):
        checkpoint(handoff, data)


@pytest.mark.parametrize("action", ["inspect", "redirect", "advance", "stop"])
def test_action_recommendation_does_not_transition_workflow(handoff, action):
    data = report(handoff)
    data["next_action"] = action
    result = checkpoint(handoff, data)
    assert result["state"] == "awaiting_review"
    assert result["acceptance"] == "not_evaluated"


def test_blockers_prevent_recommending_advance(handoff):
    data = report(handoff)
    data["blockers"] = ["Owner decision needed."]
    for action in ("continue", "advance"):
        data["next_action"] = action
        with pytest.raises(ConfigurationError, match="intervention"):
            checkpoint(handoff, data)
    data["next_action"] = "inspect"
    assert checkpoint(handoff, data)["state"] == "blocked"


@pytest.mark.parametrize("field,value", [
    ("verification", "verified"),
    ("acceptance", "passed"),
    ("next_action", "deploy"),
    ("summary", "raw\nlog"),
    ("blockers", ["same", "same"]),
    ("criterion_observations", [{"criterion_index": 2, "observation": "improved", "summary": "x"}]),
    ("criterion_observations", [{"criterion_index": 0, "observation": "passed", "summary": "x"}]),
    ("evidence_refs", [{"kind": "arbitrary_url", "id": 1}]),
    ("evidence_refs", [{"kind": "transition", "id": True}]),
    ("evidence_refs", [{"kind": "transition", "id": 1}] * 2),
])
def test_reject_invalid_or_authority_claiming_report(handoff, field, value):
    data = report(handoff)
    data[field] = value
    with pytest.raises(ConfigurationError):
        checkpoint(handoff, data)


def test_independent_drive_attempts_cannot_share_checkpoint(handoff):
    other = {**handoff, "drive_id": uid(20), "attempt_id": uid(21),
             "product_revision_id": 22, "story_revision_id": 23}
    assert checkpoint(other)["state"] == checkpoint(handoff)["state"]
    with pytest.raises(ConfigurationError, match="does not match"):
        checkpoint(other, report(handoff))


def test_closed_schema_and_bounded_criterion_observations(handoff):
    with pytest.raises(ConfigurationError):
        drive.handoff({**handoff, "provider_token": "not-allowed"})
    with pytest.raises(ConfigurationError):
        checkpoint(handoff, criterion_count=0)
    data = report(handoff)
    data["criterion_observations"] *= 2
    with pytest.raises(ConfigurationError, match="Duplicate criterion"):
        checkpoint(handoff, data)
