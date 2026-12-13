"""Drive MCP message-level fixture and canonical continuation."""
from uuid import UUID, uuid4

import pytest

from apps.demand import drives
from apps.demand.models import DriveAttempt, DriveCheckpoint
from apps.governance.models import OwnerState
from apps.governance.services import recover_owner_locally
from apps.integrations.drive_fixture import DriveFixtureProvider
from apps.integrations.provider import FixturePrincipal
from tests.apps.demand.test_drives import checkpoint, context
from tests.apps.integrations.test_context import _initialize, _rpc
from tests.apps.workflows.test_services import setup

pytestmark = pytest.mark.django_db


def fixture(owner):
    state = OwnerState.objects.get(pk=1)
    provider = DriveFixtureProvider(FixturePrincipal(owner.pk, state.epoch, state.context_namespace))
    assert "result" in _initialize(provider)
    return provider


def rpc(provider, operation, args):
    return _rpc(provider, "tools/call", {"name": "arthexis_drive_" + operation, "arguments": args})


def call(provider, operation, args):
    response = rpc(provider, operation, args)
    assert "result" in response, response
    return response["result"]["structuredContent"]


def test_chat_first_and_replacement_chat(setup):
    ctx, started = context(setup, "arthexis")
    owner = ctx["actor"]
    args = {k: v for k, v in ctx.items() if k != "actor"}
    provider = fixture(owner)
    tools = _rpc(provider, "tools/list")["result"]["tools"]
    catalog = _rpc(provider, "tools/call", {"name": "arthexis_operation_catalog", "arguments": {}})["result"]["structuredContent"]
    assert not catalog["live_provider"]
    assert {op["id"]: op["input_schema"] for op in catalog["operations"]} == {
        tool["name"]: tool["inputSchema"] for tool in tools}
    preview = call(provider, "preview", args)
    assert preview == drives.preview(**ctx)
    command = {**args, "expected_context_digest": preview["context_digest"],
               "expected_sequence": 0, "command_id": str(uuid4()), "ttl_seconds": 600}
    assert rpc(provider, "prepare", {**command, "actor_id": owner.pk})["error"]["code"] == -32602
    first = call(provider, "prepare", command)
    assert call(provider, "prepare", command) == first
    locator = {"drive_id": first["drive_id"], "attempt_id": first["handoff"]["attempt_id"],
               "handoff_digest": first["handoff_digest"]}
    data = call(provider, "context", locator)
    assert data["story"]["outcome"] == "A measurable outcome"
    assert data["story"]["criteria"] == ["Verify outcome"]
    assert not data["execution_authorized"] and not data["quality_gates_evaluated"]
    assert rpc(provider, "context", {**locator, "handoff_digest": "0"*64})["error"]["code"] == -32602
    report = checkpoint(ctx, first, started.pk)["report"]
    saved = call(provider, "checkpoint", {"attempt_id": locator["attempt_id"], "report": report})
    assert saved["verification"] == "unverified"
    assert call(provider, "inspect", {"drive_id": first["drive_id"]}) == drives.inspect(actor=owner, drive_id=UUID(first["drive_id"]))
    assert rpc(provider, "context", locator)["error"]["code"] == -32002
    replacement = fixture(owner)
    preview = call(replacement, "preview", args)
    second = call(replacement, "prepare", {**command, "expected_sequence": 1,
                  "expected_context_digest": preview["context_digest"], "command_id": str(uuid4())})
    new_context = call(replacement, "context", {"drive_id": second["drive_id"],
                       "attempt_id": second["handoff"]["attempt_id"], "handoff_digest": second["handoff_digest"]})
    assert new_context["previous_checkpoint"] == saved
    history = call(replacement, "history", {"drive_id": second["drive_id"], "after_sequence": 0, "limit": 3})
    assert len(history["attempts"]) == 2
    assert DriveAttempt.objects.count() == 2 and DriveCheckpoint.objects.count() == 1


def test_fixture_owner_epoch_abandonment_and_invalid_report(setup, django_user_model):
    ctx, started = context(setup, "imago")
    owner = ctx["actor"]
    args = {k: v for k, v in ctx.items() if k != "actor"}
    provider = fixture(owner)
    preview = call(provider, "preview", args)
    first = call(provider, "prepare", {**args, "expected_context_digest": preview["context_digest"],
                 "expected_sequence": 0, "command_id": str(uuid4()), "ttl_seconds": 600})
    attempt = first["handoff"]["attempt_id"]
    report = checkpoint(ctx, first, started.pk)["report"]
    assert rpc(provider, "checkpoint", {"attempt_id": attempt,
               "report": {**report, "verification": "verified"}})["error"]["code"] == -32602
    assert not DriveCheckpoint.objects.exists()
    abandon = {"attempt_id": attempt, "reason": "Interrupted chat", "command_id": str(uuid4())}
    receipt = call(provider, "abandon", abandon)
    assert call(provider, "abandon", abandon) == receipt
    assert rpc(provider, "checkpoint", {"attempt_id": attempt, "report": report})["error"]["code"] == -32002
    successor = django_user_model.objects.create_superuser(username="successor")
    recover_owner_locally(owner_id=successor.pk, expected_epoch=1)
    assert rpc(provider, "inspect", {"drive_id": first["drive_id"]})["error"]["code"] == -32001
    assert call(fixture(successor), "inspect", {"drive_id": first["drive_id"]})["abandonment"] == receipt


def test_replacement_chat_preserves_another_pending_story(setup):
    first, one = context(setup, "arthexis")
    other, two = context(setup, "other-product")
    owner = first["actor"]
    provider = fixture(owner)

    def prepare(session, ctx):
        args = {key: value for key, value in ctx.items() if key != "actor"}
        preview = call(session, "preview", args)
        return call(session, "prepare", {
            **args, "expected_context_digest": preview["context_digest"],
            "expected_sequence": preview["sequence"],
            "command_id": str(uuid4()), "ttl_seconds": 600,
        })

    def locator(turn):
        return {"drive_id": turn["drive_id"], "attempt_id": turn["handoff"]["attempt_id"],
                "handoff_digest": turn["handoff_digest"]}

    a = prepare(provider, first)
    b = prepare(provider, other)
    assert a["drive_id"] != b["drive_id"]
    assert rpc(provider, "context", {**locator(a), "drive_id": b["drive_id"]})["error"]["code"] == -32602
    assert rpc(provider, "checkpoint", {
        "attempt_id": locator(b)["attempt_id"], "report": checkpoint(first, a, one.pk)["report"],
    })["error"]["code"] == -32602
    report = checkpoint(first, a, one.pk)["report"]
    saved = call(provider, "checkpoint", {"attempt_id": locator(a)["attempt_id"], "report": report})

    replacement = fixture(owner)
    next_a = prepare(replacement, first)
    assert next_a["drive_id"] == a["drive_id"] and next_a["sequence"] == 2
    assert call(replacement, "context", locator(next_a))["previous_checkpoint"] == saved
    still_pending = call(replacement, "context", locator(b))
    assert still_pending["previous_checkpoint"] is None
    assert still_pending["product"]["key"] == "other-product"
    assert still_pending["story"]["key"] == "other-product-story"
    other_history = call(replacement, "history", {"drive_id": b["drive_id"], "after_sequence": 0, "limit": 3})
    assert len(other_history["attempts"]) == 1
    assert other_history["attempts"][0]["checkpoint"] is None
    assert call(replacement, "inspect", {"drive_id": b["drive_id"]})["checkpoint"] is None
    assert DriveAttempt.objects.count() == 3 and DriveCheckpoint.objects.count() == 1
