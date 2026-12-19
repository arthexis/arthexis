"""Disposable SQLite acceptance for the governed drive ledger."""
from uuid import UUID, uuid4

import pytest
from django.core.exceptions import PermissionDenied

from apps.configuration.codec import ConfigurationError
from apps.demand import drives, products, strategy
from apps.demand.models import Drive, DriveAttempt, DriveCheckpoint, ProductRevision, StrategicRevision
from apps.governance.services import GovernanceConflict, recover_owner_locally
from apps.workflows import services
from apps.workflows.models import WorkflowInstance
from tests.apps.demand.test_strategy import _args
from tests.apps.demand.test_strategic_links import _entry, _replace
from tests.apps.workflows.test_services import _start, setup

pytestmark = pytest.mark.django_db


def context(setup, key):
    owner, _, _ = setup
    started = _start(setup)
    products.revise(actor=owner, key=key, expected_revision=0, name=key,
                    lifecycle="active", components=[], metadata={}, command_id=uuid4())
    product = ProductRevision.objects.get(product__key=key)
    parent = None
    for kind in ("initiative", "investment", "feature", "story"):
        result = strategy.revise(**_args(owner, f"{key}-{kind}", kind, parent,
                                       product_revision_ids=[product.pk]))
        parent = result["item_id"]
    story = StrategicRevision.objects.get(item_id=parent)
    _replace(owner, story.item.key, [_entry("workflow", started.instance_id)])
    return dict(actor=owner, story_revision_id=story.pk, product_revision_id=product.pk,
                workflow_instance_id=started.instance_id), started


def prepare_args(ctx):
    preview = drives.preview(**ctx)
    return {**ctx, "expected_context_digest": preview["context_digest"],
            "expected_sequence": preview["sequence"], "command_id": uuid4(),
            "ttl_seconds": 600}


def checkpoint(ctx, handoff, transition_id):
    return dict(actor=ctx["actor"], attempt_id=UUID(handoff["handoff"]["attempt_id"]),
                report={"schema_version": 1, "command_id": str(uuid4()),
                        "handoff_digest": handoff["handoff_digest"],
                        "summary": "Work inspected.", "decision_summary": "Next check.",
                        "blockers": [], "criterion_observations": [],
                        "evidence_refs": [{"kind": "transition", "id": transition_id}],
                        "next_action": "continue"})


def test_persistent_checkpoint_replay_and_continuation(setup):
    ctx, started = context(setup, "arthexis")
    args = prepare_args(ctx)
    handoff = drives.prepare(**args)
    assert drives.prepare(**args) == handoff
    assert drives.preview(**ctx)["pending_checkpoint"]
    pending = drives.inspect(actor=ctx["actor"], drive_id=UUID(handoff["drive_id"]))
    assert pending["continuation"]["action"] == "inspect_existing_work"
    assert not pending["continuation"]["execution_authorized"]
    with pytest.raises(GovernanceConflict, match="unresolved"):
        drives.prepare(**prepare_args(ctx))
    data = checkpoint(ctx, handoff, started.pk)
    saved = drives.record_checkpoint(**data)
    assert drives.record_checkpoint(**data) == saved
    assert saved["verification"] == "unverified"
    assert saved["acceptance"] == "not_evaluated"
    view = drives.inspect(actor=ctx["actor"], drive_id=UUID(handoff["drive_id"]))
    assert view["checkpoint"] == saved and view["context_current"]
    assert view["chat_status"] == "unknown"
    assert view["continuation"]["action"] == "prepare_next_handoff"
    assert view["continuation"]["handoff_digest"] == handoff["handoff_digest"]
    assert not view["continuation"]["execution_authorized"]
    assert WorkflowInstance.objects.get(pk=started.instance_id).version == 1
    next_turn = drives.prepare(**prepare_args(ctx))
    assert next_turn["drive_id"] == handoff["drive_id"]
    assert next_turn["sequence"] == 2
    assert Drive.objects.count() == 1 and DriveAttempt.objects.count() == 2
    assert DriveCheckpoint.objects.count() == 1
    first_page = drives.history(actor=ctx["actor"], drive_id=UUID(handoff["drive_id"]), limit=1)
    assert first_page["attempts"][0]["checkpoint"] == saved
    assert first_page["next_cursor"] == 1
    second_page = drives.history(actor=ctx["actor"], drive_id=UUID(handoff["drive_id"]), after_sequence=1)
    assert second_page["attempts"][0]["sequence"] == 2
    assert second_page["next_cursor"] is None
    with pytest.raises(ConfigurationError):
        DriveCheckpoint.objects.update(state="accepted")


def test_invalid_evidence_stale_context_and_owner(setup, django_user_model):
    ctx, started = context(setup, "imago")
    args = prepare_args(ctx)
    handoff = drives.prepare(**args)
    data = checkpoint(ctx, handoff, started.pk)
    other = django_user_model.objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        drives.record_checkpoint(**{**data, "actor": other})
    with pytest.raises(ConfigurationError, match="outside"):
        drives.record_checkpoint(**{**data, "report": {**data["report"],
            "evidence_refs": [{"kind": "transition", "id": started.pk + 100}]}})
    preview = services.preview_transition(actor=ctx["actor"], instance_id=started.instance_id, outcome="approve")
    services.transition(actor=ctx["actor"], instance_id=started.instance_id, outcome="approve",
                        expected_version=preview["version"], expected_subject_version=preview["subject_version"],
                        approval_digest=preview["approval_digest"], command_id=uuid4())
    with pytest.raises(ConfigurationError, match="pins changed"):
        drives.record_checkpoint(**data)
    view = drives.inspect(actor=ctx["actor"], drive_id=UUID(handoff["drive_id"]))
    assert not view["context_current"] and view["checkpoint"] is None
    assert view["continuation"]["action"] == "review_changed_context"
    recover_owner_locally(owner_id=other.pk, expected_epoch=1)
    with pytest.raises(GovernanceConflict):
        drives.record_checkpoint(**{**data, "actor": other})
    assert DriveCheckpoint.objects.count() == 0


def test_conflicting_command_and_checkpoint_identity(setup):
    ctx, started = context(setup, "product")
    args = prepare_args(ctx)
    handoff = drives.prepare(**args)
    with pytest.raises(GovernanceConflict, match="identity"):
        drives.prepare(**{**args, "ttl_seconds": 601})
    data = checkpoint(ctx, handoff, started.pk)
    drives.record_checkpoint(**data)
    with pytest.raises(GovernanceConflict, match="identity"):
        drives.record_checkpoint(**{**data, "report": {**data["report"], "summary": "Different"}})
    with pytest.raises(GovernanceConflict, match="already checkpointed"):
        drives.record_checkpoint(**{**data, "report": {**data["report"], "command_id": str(uuid4())}})
    assert DriveCheckpoint.objects.count() == 1


def test_expired_or_superseded_handoff_requires_explicit_abandonment(setup, monkeypatch):
    ctx, started = context(setup, "recovery")
    first = drives.prepare(**prepare_args(ctx))
    data = checkpoint(ctx, first, started.pk)
    monkeypatch.setattr(drives, "_now", lambda: first["handoff"]["expires_at"])
    view = drives.inspect(actor=ctx["actor"], drive_id=UUID(first["drive_id"]))
    assert view["continuation"]["action"] == "review_expired_handoff"
    with pytest.raises(ConfigurationError, match="expired"):
        drives.record_checkpoint(**data)
    with pytest.raises(GovernanceConflict, match="unresolved"):
        drives.prepare(**prepare_args(ctx))
    args = dict(actor=ctx["actor"], attempt_id=data["attempt_id"],
                reason="Replace interrupted chat.", command_id=uuid4())
    receipt = drives.abandon(**args)
    assert drives.abandon(**args) == receipt
    assert receipt["chat_status"] == "unknown"
    with pytest.raises(GovernanceConflict, match="abandoned"):
        drives.record_checkpoint(**data)
    next_turn = drives.prepare(**prepare_args(ctx))
    assert next_turn["sequence"] == 2
    assert next_turn["drive_id"] == first["drive_id"]


def test_independent_products_can_hold_separate_handoffs(setup):
    first, one = context(setup, "first")
    second, two = context(setup, "second")
    a = drives.prepare(**prepare_args(first))
    b = drives.prepare(**prepare_args(second))
    assert a["drive_id"] != b["drive_id"]
    assert drives.preview(**first)["pending_checkpoint"]
    data = checkpoint(second, b, one.pk)
    with pytest.raises(ConfigurationError, match="outside"):
        drives.record_checkpoint(**data)
    saved = drives.record_checkpoint(**checkpoint(second, b, two.pk))
    assert saved["state"] == "awaiting_continuation"
    assert drives.preview(**first)["pending_checkpoint"]


def test_continuation_stops_at_blocked_and_replays_advisory(setup):
    from apps.configuration.codec import digest
    from apps.demand import drive_operations

    ctx, started = context(setup, "blocked-next")
    handoff = drives.prepare(**prepare_args(ctx))
    data = checkpoint(ctx, handoff, started.pk)
    data["report"]["blockers"] = ["Independent evidence unavailable."]
    data["report"]["next_action"] = "inspect"
    receipt = drives.record_checkpoint(**data)
    view = drive_operations.call(actor=ctx["actor"], operation="arthexis_drive_inspect",
                                  arguments={"drive_id": handoff["drive_id"]})
    plan = view["continuation"]
    assert plan["action"] == "resolve_blockers"
    assert plan["evidence_digest"] == receipt["digest"]
    assert not plan["execution_authorized"]
    assert plan["digest"] == digest({k: v for k, v in plan.items() if k != "digest"})
    assert view == drive_operations.call(actor=ctx["actor"], operation="arthexis_drive_inspect",
                                         arguments={"drive_id": handoff["drive_id"]})
    assert DriveAttempt.objects.count() == DriveCheckpoint.objects.count() == 1
