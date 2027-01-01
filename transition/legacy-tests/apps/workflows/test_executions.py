"""Fixture-only action admission, evidence, and crash recovery."""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.utils import timezone

from apps.configuration import services as config
from apps.configuration.codec import ConfigurationError
from apps.events.models import EventEnvelope
from apps.governance.services import bootstrap_owner, recover_owner_locally
from apps.workflows import definitions, executions, fixture_provider, services
from apps.workflows.definitions import WorkflowConflict
from apps.workflows.models import ActionIntent, Execution, ExecutionEvent, FixtureReceipt

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def work(django_user_model):
    owner = django_user_model.objects.create_superuser(username="action-owner")
    bootstrap_owner(actor=owner)
    draft = config.create_definition(
        actor=owner, key="work",
        document={"schema_version": 1, "kind": "record", "fields": []},
    )
    draft = config.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    schema = config.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    subject = config.create_record(actor=owner, revision_id=schema.pk, values={}, relations={})
    graph = {
        "schema_version": 1, "subject": {"definition": "work", "revision": 1},
        "start": "wait", "steps": {
            "wait": {"kind": "wait", "edges": {"continue": {"target": "done"}}},
            "done": {"kind": "terminal", "result": "success"},
        },
    }
    draft = definitions.create_definition(actor=owner, key="action", graph=graph)
    draft = definitions.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    revision = definitions.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    started = services.start(
        actor=owner, revision_id=revision.pk, subject_id=subject.pk,
        expected_subject_version=subject.version, command_id=uuid4(),
    )
    return owner, subject, started.instance_id


def _queue(work, *, succeed=True):
    owner, _, instance_id = work
    action = "fixture.apply"
    inputs = {"amount": 42, "succeed": succeed}
    preview = executions.preview(actor=owner, instance_id=instance_id, action=action, inputs=inputs)
    args = dict(actor=owner, instance_id=instance_id, action=action, inputs=inputs,
                approval_digest=preview["approval_digest"], command_id=uuid4())
    return executions.queue(**args), args


def _claim(owner, execution):
    return executions.claim(actor=owner, execution_id=execution.pk, expected_version=execution.version)


def _dispatch(owner, execution):
    return executions.dispatch(actor=owner, execution_id=execution.pk,
                               expected_version=execution.version, fence=execution.fence)


def _reconcile(owner, execution):
    return executions.reconcile(actor=owner, execution_id=execution.pk, expected_version=execution.version)


def _cancel(owner, execution):
    return executions.cancel(actor=owner, execution_id=execution.pk, expected_version=execution.version)


def test_catalog_rejects_unknown_and_malformed_actions(work, django_user_model):
    owner, _, instance_id = work
    assert {entry["action"] for entry in executions.discover(actor=owner)} == {
        "fixture.inspect", "fixture.apply", "fixture.github.dispatch", "fixture.agentops.submit",
        "fixture.gway.deploy", "fixture.gway.rollback",
    }
    for action, inputs in (
        ("shell.exec", {}),
        ("fixture.inspect", {"amount": True}),
        ("fixture.apply", {"amount": 1, "succeed": True, "extra": "no"}),
        ("fixture.inspect", {"amount": 1000001}),
    ):
        with pytest.raises(ConfigurationError):
            executions.preview(actor=owner, instance_id=instance_id, action=action, inputs=inputs)
    other = django_user_model.objects.create_user(username="delegate")
    with pytest.raises(PermissionDenied):
        executions.discover(actor=other)


@pytest.mark.parametrize("succeed", [True, False])
def test_exact_queue_retry_and_verified_terminal_result(work, succeed):
    owner, _, instance_id = work
    before = services.preview_transition(actor=owner, instance_id=instance_id, outcome="continue")
    execution, args = _queue(work, succeed=succeed)
    assert executions.queue(**args).pk == execution.pk
    with pytest.raises(WorkflowConflict):
        executions.queue(**{**args, "inputs": {"amount": 43, "succeed": succeed}})
    with pytest.raises(WorkflowConflict):
        executions.queue(**{**args, "command_id": uuid4()})
    with pytest.raises(WorkflowConflict):
        services.preview_transition(actor=owner, instance_id=instance_id, outcome="continue")
    claimed = _claim(owner, execution)
    done = _dispatch(owner, claimed)
    assert done.state == ("succeeded" if succeed else "failed")
    assert FixtureReceipt.objects.count() == 1
    assert done.intent.invocation_id == execution.intent.invocation_id
    with pytest.raises(WorkflowConflict):
        _dispatch(owner, claimed)
    assert _reconcile(owner, done).version == done.version
    assert FixtureReceipt.objects.count() == 1
    state = executions.inspect(actor=owner, execution_id=done.pk)
    assert [item["state"] for item in state["history"]] == [
        "queued", "claimed", "dispatching", done.state,
    ]
    assert EventEnvelope.objects.filter(event_type="workflow.execution.changed").count() == 4
    with pytest.raises(ConfigurationError):
        ActionIntent.objects.filter(pk=done.intent_id).update(inputs={})
    with pytest.raises(ConfigurationError):
        ExecutionEvent.objects.filter(execution=done).delete()
    with pytest.raises(WorkflowConflict):
        services.transition(
            actor=owner, instance_id=instance_id, outcome="continue",
            expected_version=before["version"], expected_subject_version=before["subject_version"],
            approval_digest=before["approval_digest"], command_id=uuid4(),
        )
    after = services.preview_transition(actor=owner, instance_id=instance_id, outcome="continue")
    assert after["execution"]["state"] == done.state


def test_crash_before_dispatch_claim_recovery_and_fencing(work, monkeypatch):
    owner, _, _ = work
    execution, _ = _queue(work)
    old = _claim(owner, execution)
    now = timezone.now()
    monkeypatch.setattr(timezone, "now", lambda: now + timedelta(seconds=61))
    new = _claim(owner, old)
    assert new.fence == old.fence + 1
    with pytest.raises(WorkflowConflict):
        executions.dispatch(actor=owner, execution_id=new.pk,
                            expected_version=new.version, fence=old.fence)
    assert FixtureReceipt.objects.count() == 0
    assert _dispatch(owner, new).state == "succeeded"


def test_crash_after_admission_never_replays(work, monkeypatch):
    owner, _, instance_id = work
    execution, _ = _queue(work)
    claimed = _claim(owner, execution)
    admitted = executions._begin_dispatch(
        actor=owner, execution_id=claimed.pk, expected_version=claimed.version, fence=claimed.fence,
    )
    assert connection.get_autocommit()
    unknown = _reconcile(owner, admitted)
    assert unknown.state == "uncertain"
    with pytest.raises(WorkflowConflict):
        _claim(owner, unknown)
    with pytest.raises(WorkflowConflict):
        _dispatch(owner, unknown)
    assert _cancel(owner, unknown).state == "uncertain"
    with pytest.raises(WorkflowConflict):
        services.preview_transition(actor=owner, instance_id=instance_id, outcome="continue")
    assert FixtureReceipt.objects.count() == 0


def test_crash_after_fixture_effect_and_lost_response(work, monkeypatch):
    owner, _, _ = work
    execution, _ = _queue(work)
    claimed = _claim(owner, execution)
    original = fixture_provider.execute

    def lost(intent, fence):
        original(intent, fence)
        raise RuntimeError("lost response")

    monkeypatch.setattr(fixture_provider, "execute", lost)
    result = _dispatch(owner, claimed)
    assert result.state == "succeeded"
    assert FixtureReceipt.objects.count() == 1
    assert result.history.last().evidence["invocation_id"] == str(result.intent.invocation_id)


def test_missing_unavailable_mismatched_receipt_and_late_observation(work, monkeypatch):
    owner, _, _ = work
    execution, _ = _queue(work)
    claimed = _claim(owner, execution)
    admitted = executions._begin_dispatch(
        actor=owner, execution_id=claimed.pk, expected_version=claimed.version, fence=claimed.fence,
    )
    receipt = fixture_provider.execute(admitted.intent, admitted.fence)

    def unavailable(_):
        raise RuntimeError("fixture unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(fixture_provider, "observe", unavailable)
        unknown = _reconcile(owner, admitted)
    assert unknown.state == "uncertain"
    receipt.fence += 1
    with monkeypatch.context() as patch:
        patch.setattr(fixture_provider, "observe", lambda _: receipt)
        unknown = _reconcile(owner, unknown)
    assert unknown.state == "uncertain"
    cancelled = _cancel(owner, unknown)
    assert cancelled.state == "uncertain"
    assert _reconcile(owner, cancelled).state == "succeeded"
    assert FixtureReceipt.objects.count() == 1


def test_stale_subject_and_owner_recovery_prevent_dispatch(work, django_user_model):
    owner, subject, _ = work
    execution, _ = _queue(work)
    claimed = _claim(owner, execution)
    config.update_record(actor=owner, record_id=subject.pk, expected_version=subject.version,
                         values={}, relations={})
    with pytest.raises(WorkflowConflict):
        _dispatch(owner, claimed)
    second = django_user_model.objects.create_superuser(username="recovered-owner")
    recover_owner_locally(owner_id=second.pk, expected_epoch=1)
    with pytest.raises(PermissionDenied):
        _dispatch(owner, claimed)
    with pytest.raises(WorkflowConflict):
        _dispatch(second, claimed)
    assert _cancel(second, claimed).state == "cancelled"
    assert FixtureReceipt.objects.count() == 0


def test_queue_outbox_failure_rolls_back_everything(work, monkeypatch):
    owner, _, instance_id = work
    inputs = {"amount": 1}
    preview = executions.preview(actor=owner, instance_id=instance_id, action="fixture.inspect", inputs=inputs)

    def fail(**kwargs):
        raise RuntimeError("outbox unavailable")

    monkeypatch.setattr(executions, "publish", fail)
    with pytest.raises(RuntimeError):
        executions.queue(actor=owner, instance_id=instance_id, action="fixture.inspect", inputs=inputs,
                         approval_digest=preview["approval_digest"], command_id=uuid4())
    assert not ActionIntent.objects.exists()
    assert not Execution.objects.exists()
    assert not ExecutionEvent.objects.exists()


def test_fixture_requires_committed_admission_and_uses_stored_intent(work):
    owner, _, _ = work
    execution, _ = _queue(work)
    with pytest.raises(ValueError):
        fixture_provider.execute(execution.intent, 1)
    claimed = _claim(owner, execution)
    with pytest.raises(ValueError):
        fixture_provider.execute(claimed.intent, claimed.fence)
    admitted = executions._begin_dispatch(
        actor=owner, execution_id=claimed.pk, expected_version=claimed.version, fence=claimed.fence,
    )
    with pytest.raises(ValueError):
        fixture_provider.execute(admitted.intent, True)
    admitted.intent.inputs = {"amount": 999, "succeed": True}
    receipt = fixture_provider.execute(admitted.intent, admitted.fence)
    assert receipt.result == {"amount": 42}
    assert _reconcile(owner, admitted).state == "succeeded"


def test_boolean_receipt_fence_is_not_integer_evidence(work, monkeypatch):
    owner, _, _ = work
    execution, _ = _queue(work)
    claimed = _claim(owner, execution)
    admitted = executions._begin_dispatch(
        actor=owner, execution_id=claimed.pk, expected_version=claimed.version, fence=claimed.fence,
    )
    receipt = fixture_provider.execute(admitted.intent, admitted.fence)
    receipt.fence = True
    with monkeypatch.context() as patch:
        patch.setattr(fixture_provider, "observe", lambda _: receipt)
        unknown = _reconcile(owner, admitted)
    assert unknown.state == "uncertain"
    assert _reconcile(owner, unknown).state == "succeeded"
