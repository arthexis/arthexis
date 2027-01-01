"""Durable v2 parent commands and per-token sequential action admission."""

from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied

from apps.governance.services import recover_owner_locally
from apps.workflows import executions, live, monitor, services
from apps.workflows.definitions import WorkflowConflict
from apps.workflows.models import ChildToken, GroupSettlement, TokenGroup, WorkflowInstance
from tests.apps.workflows.test_designer import _graph, _publish, setup
from tests.apps.workflows.test_services import _args

pytestmark = pytest.mark.django_db(transaction=True)


def _start(setup):
    owner, subject, child = setup
    revision = _publish(owner, _graph(child))
    receipt = services.start(actor=owner, revision_id=revision.pk, subject_id=subject.pk,
                             expected_subject_version=subject.version, command_id=uuid4())
    return owner, receipt.instance_id


def _command_args(owner, parent, operation, outcome=""):
    view = live.preview(actor=owner, instance_id=parent, operation=operation, outcome=outcome)
    return dict(actor=owner, instance_id=parent, operation=operation, outcome=outcome,
                expected_version=view["version"], expected_subject_version=view["subject_version"],
                approval_digest=view["approval_digest"], command_id=uuid4())


def _command(owner, parent, operation, outcome=""):
    return live.command(**_command_args(owner, parent, operation, outcome))


def _children(parent):
    group = TokenGroup.objects.filter(parent_id=parent, settlement__isnull=True).get()
    return {token.name: token.instance_id for token in group.tokens.all()}


def _finish(owner, child):
    services.transition(**_args(owner, child, "approve"))
    return services.transition(**_args(owner, child, "continue"))


def _wait_action(owner, child):
    services.transition(**_args(owner, child, "approve"))
    view = executions.preview(actor=owner, instance_id=child, action="fixture.apply",
                              inputs={"amount": 1, "succeed": True})
    return executions.queue(actor=owner, instance_id=child, action="fixture.apply",
                            inputs=view["inputs"], approval_digest=view["approval_digest"], command_id=uuid4())


def test_fork_join_loop_and_subflow_are_durable(setup):
    owner, parent = _start(setup)
    with pytest.raises(WorkflowConflict):
        services.preview_transition(actor=owner, instance_id=parent, outcome="joined")
    args = _command_args(owner, parent, "open")
    receipt = live.command(**args)
    assert live.command(**args).pk == receipt.pk
    children = _children(parent)
    assert len(set(children.values())) == 2
    _finish(owner, children["alpha"])
    with pytest.raises(WorkflowConflict):
        _command(owner, parent, "settle")
    _finish(owner, children["beta"])
    snapshot = monitor.snapshot(actor=owner, instance_id=parent)
    assert all(t["status"] == "success" for t in snapshot["groups"][0]["tokens"])
    args = _command_args(owner, parent, "settle")
    assert live.command(**args).target_step == "loop"
    assert live.command(**args).target_step == "loop"
    assert GroupSettlement.objects.count() == 1
    iterations = []
    for count in (1, 2):
        _command(owner, parent, "open")
        child = _children(parent)["iteration"]
        iterations.append(child)
        _finish(owner, child)
        receipt = _command(owner, parent, "settle")
        assert receipt.target_step == ("loop" if count == 1 else "sub")
    assert iterations[0] != iterations[1]
    _command(owner, parent, "open")
    _finish(owner, _children(parent)["iteration"])
    assert _command(owner, parent, "settle").status == "success"
    state = monitor.snapshot(actor=owner, instance_id=parent)
    assert state["status"] == "success"
    assert [g["iteration"] for g in state["groups"]] == [1, 1, 2, 1]
    assert all(g["result"] == "success" for g in state["groups"])
    assert ChildToken.objects.count() == 5
    assert services.inspect(actor=owner, instance_id=parent)["groups"] == state["groups"]


def test_failure_drains_queued_sibling_and_blocks_actions(setup):
    owner, parent = _start(setup)
    _command(owner, parent, "open")
    children = _children(parent)
    queued = _wait_action(owner, children["beta"])
    with pytest.raises(WorkflowConflict):
        executions.preview(actor=owner, instance_id=children["beta"], action="fixture.gway.deploy", inputs={})
    services.transition(**_args(owner, children["alpha"], "reject"))
    with pytest.raises(WorkflowConflict):
        executions.claim(actor=owner, execution_id=queued.pk, expected_version=queued.version)
    assert _command(owner, parent, "settle").status == "failure"
    queued.refresh_from_db()
    assert queued.state == "cancelled"
    assert WorkflowInstance.objects.get(pk=children["beta"]).status == "cancelled"
    state = monitor.snapshot(actor=owner, instance_id=parent)
    assert state["groups"][0]["result"] == "failure"
    assert state["executions"][0]["state"] == "cancelled"


def test_possible_delivery_blocks_cancel_until_reconciliation(setup):
    from apps.workflows import fixture_provider

    owner, parent = _start(setup)
    _command(owner, parent, "open")
    children = _children(parent)
    queued = _wait_action(owner, children["beta"])
    claimed = executions.claim(actor=owner, execution_id=queued.pk, expected_version=queued.version)
    admitted = executions._begin_dispatch(actor=owner, execution_id=claimed.pk,
                                          expected_version=claimed.version, fence=claimed.fence)
    assert _command(owner, parent, "cancel").status == "cancelling"
    with pytest.raises(WorkflowConflict):
        _command(owner, parent, "cancel")
    unknown = executions.reconcile(actor=owner, execution_id=admitted.pk, expected_version=admitted.version)
    assert unknown.state == "uncertain"
    with pytest.raises(WorkflowConflict):
        executions.dispatch(actor=owner, execution_id=unknown.pk,
                            expected_version=unknown.version, fence=unknown.fence)
    # Delayed first delivery from the already committed admission.
    fixture_provider.execute(admitted.intent, admitted.fence)
    done = executions.reconcile(actor=owner, execution_id=unknown.pk, expected_version=unknown.version)
    assert done.state == "succeeded"
    assert _command(owner, parent, "cancel").status == "cancelled"
    assert monitor.snapshot(actor=owner, instance_id=parent)["groups"][0]["result"] == "cancelled"


def test_child_action_receipt_and_cursor_change_without_parent_transition(setup):
    owner, parent = _start(setup)
    _command(owner, parent, "open")
    child = _children(parent)["alpha"]
    first = monitor.snapshot(actor=owner, instance_id=parent)
    queued = _wait_action(owner, child)
    claimed = executions.claim(actor=owner, execution_id=queued.pk, expected_version=queued.version)
    done = executions.dispatch(actor=owner, execution_id=claimed.pk, expected_version=claimed.version,
                               fence=claimed.fence)
    assert done.state == "succeeded"
    second = monitor.snapshot(actor=owner, instance_id=parent)
    assert first["sequence"] == second["sequence"] and first["cursor"] != second["cursor"]
    assert second["executions"][0]["child"] == child
    assert second["executions"][0]["state"] == "succeeded"


def test_stale_parent_approval_and_recovery(setup, django_user_model):
    owner, parent = _start(setup)
    _command(owner, parent, "open")
    children = _children(parent)
    preview = _command_args(owner, parent, "cancel")
    _finish(owner, children["alpha"])
    with pytest.raises(WorkflowConflict):
        live.command(**preview)
    new_owner = django_user_model.objects.create_superuser(username="new-owner")
    recover_owner_locally(owner_id=new_owner.pk, expected_epoch=1)
    with pytest.raises(PermissionDenied):
        _command(owner, parent, "cancel")
    assert _command(new_owner, parent, "cancel").status == "cancelled"


def test_subworkflow_failure_propagates(setup):
    owner, parent = _start(setup)
    _command(owner, parent, "open")
    for child in _children(parent).values():
        _finish(owner, child)
    _command(owner, parent, "settle")
    for _ in range(2):
        _command(owner, parent, "open")
        _finish(owner, _children(parent)["iteration"])
        _command(owner, parent, "settle")
    _command(owner, parent, "open")
    services.transition(**_args(owner, _children(parent)["iteration"], "reject"))
    assert _command(owner, parent, "settle").status == "failure"


def test_root_wait_action_requires_reconciliation(setup):
    owner, subject, child = setup
    graph = _graph(child)
    graph["steps"]["root-wait"] = {"kind": "wait", "edges": {"continue": {"target": "fork"}}}
    graph["start"] = "root-wait"
    revision = _publish(owner, graph)
    parent = services.start(actor=owner, revision_id=revision.pk, subject_id=subject.pk,
                            expected_subject_version=subject.version, command_id=uuid4()).instance_id
    view = executions.preview(actor=owner, instance_id=parent, action="fixture.inspect", inputs={"amount": 1})
    queued = executions.queue(actor=owner, instance_id=parent, action="fixture.inspect",
                              inputs=view["inputs"], approval_digest=view["approval_digest"], command_id=uuid4())
    with pytest.raises(WorkflowConflict):
        _command(owner, parent, "route", "continue")
    claimed = executions.claim(actor=owner, execution_id=queued.pk, expected_version=queued.version)
    done = executions.dispatch(actor=owner, execution_id=claimed.pk, expected_version=claimed.version,
                               fence=claimed.fence)
    assert done.state == "succeeded"
    assert _command(owner, parent, "route", "continue").target_step == "fork"
    assert monitor.snapshot(actor=owner, instance_id=parent)["executions"][0]["token"] == "root"


def test_manual_advanced_preview_and_context_staleness(setup):
    from django.test import Client
    from django.urls import reverse
    from apps.integrations.context import check_context, export_context

    owner, parent = _start(setup)
    client = Client(enforce_csrf_checks=True)
    client.force_login(owner)
    url = reverse("admin:workflow-command", args=(parent,))
    response = client.get(reverse("admin:workflow-monitor", args=(parent,)))
    assert response.status_code == 200 and b"Open group" in response.content
    assert client.post(url, {"phase": "preview", "operation": "open"}).status_code == 403
    csrf = client.cookies["csrftoken"].value
    preview = client.post(url, {"phase": "preview", "operation": "open", "csrfmiddlewaretoken": csrf})
    assert preview.status_code == 200
    data = _command_args(owner, parent, "open")
    data.pop("actor")
    data.pop("instance_id")
    response = client.post(url, {**data, "phase": "commit", "csrfmiddlewaretoken": csrf})
    assert response.status_code == 302
    envelope = export_context(actor=owner, kind="workflow", resource_id=parent)
    _finish(owner, _children(parent)["alpha"])
    assert check_context(actor=owner, envelope=envelope)["status"] == "stale"


def test_channels_catchup_includes_child_changes(setup, settings):
    from asgiref.sync import async_to_sync
    from channels.db import database_sync_to_async
    from tests.apps.workflows.test_monitor import _session, _socket, _sync

    settings.ALLOWED_HOSTS = ["testserver"]
    owner, parent = _start(setup)
    _, cookie = _session(owner, settings)
    _command(owner, parent, "open")
    child = _children(parent)["alpha"]

    async def exchange():
        socket = _socket(parent, cookie)
        assert (await socket.connect())[0]
        first = await _sync(socket, None)
        await socket.disconnect()
        await database_sync_to_async(_finish)(owner, child)
        second = _socket(parent, cookie)
        assert (await second.connect())[0]
        reply = await _sync(second, first["cursor"], 2)
        assert reply["type"] == "snapshot"
        assert reply["snapshot"]["sequence"] == first["snapshot"]["sequence"]
        assert reply["snapshot"]["groups"][0]["tokens"][0]["status"] == "success"
        assert (await _sync(second, reply["cursor"], 3))["type"] == "unchanged"
        await second.disconnect()

    async_to_sync(exchange)()


def test_explicit_child_cancelled_outcome_propagates(setup):
    from copy import deepcopy

    owner, subject, child = setup
    graph = deepcopy(child.graph)
    graph["steps"]["review"]["edges"]["cancel"] = {"target": "cancelled"}
    graph["steps"]["cancelled"] = {"kind": "terminal", "result": "cancelled"}
    cancelled_child = _publish(owner, graph, key="cancel-child")
    revision = _publish(owner, _graph(cancelled_child))
    parent = services.start(actor=owner, revision_id=revision.pk, subject_id=subject.pk,
                            expected_subject_version=subject.version, command_id=uuid4()).instance_id
    _command(owner, parent, "open")
    children = _children(parent)
    services.transition(**_args(owner, children["alpha"], "cancel"))
    assert _command(owner, parent, "settle").status == "cancelled"
    state = monitor.snapshot(actor=owner, instance_id=parent)
    assert state["groups"][0]["result"] == "cancelled"
    assert all(token["status"] == "cancelled" for token in state["groups"][0]["tokens"])
