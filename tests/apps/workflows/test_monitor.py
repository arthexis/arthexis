"""Durable browser monitor, including independent Channels sessions."""

import asyncio
import math
from time import perf_counter
from uuid import uuid4

import pytest
from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.sessions.models import Session
from django.core.exceptions import PermissionDenied
from django.test import Client
from django.urls import reverse

from apps.configuration import services as config
from apps.demand import services as demand, workspace
from apps.governance.models import GovernanceEvent
from apps.governance.services import bootstrap_owner, recover_owner_locally
from apps.workflows import definitions, executions, monitor, services
from apps.workflows.definitions import WorkflowConflict
from apps.workflows.models import ExecutionEvent, WorkflowDefinition, WorkflowInstance

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def work(django_user_model, settings):
    settings.ALLOWED_HOSTS = ["testserver"]
    owner = django_user_model.objects.create_superuser(username="monitor-owner")
    bootstrap_owner(actor=owner)
    draft = config.create_definition(actor=owner, key="work", document={
        "schema_version": 1, "kind": "record",
        "fields": [{"id": "private", "type": "string"}],
    })
    draft = config.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    schema = config.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    subject = config.create_record(actor=owner, revision_id=schema.pk,
                                  values={"private": "never-render-this"}, relations={})
    steps = {
        f"step-{index}": {"kind": "wait", "edges": {"continue": {"target": f"step-{index + 1}"}}}
        for index in range(10)
    }
    steps["step-10"] = {"kind": "terminal", "result": "success"}
    graph = {"schema_version": 1, "subject": {"definition": "work", "revision": 1},
             "start": "step-0", "steps": steps}
    draft = definitions.create_definition(actor=owner, key="flow", graph=graph)
    draft = definitions.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    revision = definitions.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    started = services.start(actor=owner, revision_id=revision.pk, subject_id=subject.pk,
                             expected_subject_version=1, command_id=uuid4())
    item = demand.create_demand(actor=owner, record_id=subject.pk, kind="request")
    workspace.select_workflow(actor=owner, demand_id=item.pk, workflow_id=started.instance_id,
                              expected_version=1)
    return owner, subject, started.instance_id


def _advance(owner, instance_id):
    intent = services.preview_transition(actor=owner, instance_id=instance_id, outcome="continue")
    return services.transition(actor=owner, instance_id=instance_id, outcome="continue",
                               expected_version=intent["version"],
                               expected_subject_version=intent["subject_version"],
                               approval_digest=intent["approval_digest"], command_id=uuid4())


def _session(owner, settings):
    client = Client()
    client.force_login(owner)
    key = client.cookies[settings.SESSION_COOKIE_NAME].value
    return key, (settings.SESSION_COOKIE_NAME + "=" + key).encode()


def _socket(instance_id, cookie=None, origin=b"http://testserver"):
    from arthexis.asgi import application

    headers = [(b"host", b"testserver")]
    if origin is not None:
        headers.append((b"origin", origin))
    if cookie is not None:
        headers.append((b"cookie", cookie))
    return WebsocketCommunicator(application, f"/workbench/ws/workspace/workflow/{instance_id}/", headers=headers)


async def _sync(socket, cursor, request=1):
    await socket.send_json_to({"type": "sync", "cursor": cursor, "request": request})
    result = await socket.receive_json_from(timeout=5)
    assert result["request"] == request
    return result


def test_snapshot_is_ledger_bound_redacted_and_read_only(work, django_user_model):
    owner, subject, instance_id = work
    before = GovernanceEvent.objects.count()
    first = monitor.snapshot(actor=owner, instance_id=instance_id)
    assert first["sequence"] == 1
    assert first["diagram"]["nodes"][0]["id"] == "step-0"
    assert first == monitor.snapshot(actor=owner, instance_id=instance_id)
    assert "never-render-this" not in str(first)
    assert GovernanceEvent.objects.count() == before
    other = django_user_model.objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        monitor.snapshot(actor=other, instance_id=instance_id)
    config.update_record(actor=owner, record_id=subject.pk, expected_version=1,
                         values={"private": "updated"}, relations={})
    second = monitor.snapshot(actor=owner, instance_id=instance_id)
    assert second["sequence"] == 1 and second["subject_version"] == 2
    assert second["cursor"] != first["cursor"]
    # Deliberate inconsistent projection in disposable DB, not supported API.
    WorkflowInstance.objects.filter(pk=instance_id).update(version=2)
    with pytest.raises(WorkflowConflict):
        monitor.snapshot(actor=owner, instance_id=instance_id)


def test_manual_monitor_access_and_text_alternative(work, settings, django_user_model):
    owner, _, instance_id = work
    url = reverse("admin:workflow-monitor", args=(instance_id,))
    client = Client()
    assert client.get(url).status_code == 403
    other = django_user_model.objects.create_superuser(username="other")
    client.force_login(other)
    assert client.get(url).status_code == 403
    client.force_login(owner)
    response = client.get(url)
    assert response.status_code == 200
    assert b"Text alternative" in response.content and b"step-0" in response.content
    assert f"<title>flow #{instance_id} · Workflow | Arthexis</title>".encode() in response.content
    assert b"never-render-this" not in response.content
    assert "no-store" in response["Cache-Control"]
    assert client.post(url).status_code == 405
    assert b"Live workflow monitor" in client.get(reverse("admin:demand-workspace")).content


def test_monitor_title_without_definition_name(work, client):
    owner, _, instance_id = work
    # Deliberately blank legacy identity in the disposable database.
    WorkflowDefinition.objects.filter(key="flow").update(key="")
    client.force_login(owner)
    response = client.get(reverse("admin:workflow-monitor", args=(instance_id,)))
    assert response.status_code == 200
    assert f"<title>Workflow #{instance_id} | Arthexis</title>".encode() in response.content
    assert b"never-render-this" not in response.content


def test_two_clients_catchup_and_commit_to_message_latency(work, settings, record_property):
    owner, _, instance_id = work
    _, cookie1 = _session(owner, settings)
    _, cookie2 = _session(owner, settings)

    async def exchange():
        first, second = _socket(instance_id, cookie1), _socket(instance_id, cookie2)
        assert (await first.connect())[0] and (await second.connect())[0]
        initial = (await _sync(first, None))["snapshot"]
        assert (await _sync(second, None))["snapshot"] == initial
        assert (await _sync(first, initial["cursor"], 2))["type"] == "unchanged"
        cursor = initial["cursor"]
        samples = []
        for index in range(10):
            await database_sync_to_async(_advance)(owner, instance_id)
            committed = perf_counter()
            # Worst-phase healthy browser cadence; no broker or timer claims.
            await asyncio.sleep(0.75)
            reply = await _sync(first, cursor, index + 3)
            samples.append(perf_counter() - committed)
            assert reply["snapshot"]["sequence"] == index + 2
            cursor = reply["cursor"]
        # Second client missed all notifications; old cursor recovers full ledger.
        final = await _sync(second, initial["cursor"], 99)
        assert final["snapshot"]["sequence"] == 11
        assert final["snapshot"]["status"] == "success"
        assert [row["sequence"] for row in final["snapshot"]["history"]] == list(range(1, 12))
        # Duplicate and out-of-order requests are comparison-only.
        assert await _sync(second, initial["cursor"], 99) == final
        older = await _sync(second, initial["cursor"], 2)
        assert older["snapshot"] == final["snapshot"]
        await second.disconnect()
        second = _socket(instance_id, cookie2)
        assert (await second.connect())[0]
        assert (await _sync(second, initial["cursor"]))["snapshot"] == final["snapshot"]
        await second.disconnect()
        await first.disconnect()
        return samples

    samples = async_to_sync(exchange)()
    p95 = sorted(samples)[math.ceil(0.95 * len(samples)) - 1]
    record_property("monitor_commit_to_message_p95_seconds", p95)
    print(f"MONITOR_COMMIT_TO_MESSAGE_P95_SECONDS={p95:.3f}; samples={len(samples)}")


def test_execution_sequence_and_revocable_session(work, settings):
    owner, _, instance_id = work
    key, cookie = _session(owner, settings)
    preview = executions.preview(actor=owner, instance_id=instance_id,
                                 action="fixture.inspect", inputs={"amount": 7})

    async def exchange():
        socket = _socket(instance_id, cookie)
        assert (await socket.connect())[0]
        first = await _sync(socket, None)
        assert first["snapshot"]["executions"] == []
        queued = await database_sync_to_async(executions.queue)(
            actor=owner, instance_id=instance_id, action="fixture.inspect", inputs={"amount": 7},
            approval_digest=preview["approval_digest"], command_id=uuid4(),
        )
        reply = await _sync(socket, first["cursor"], 2)
        assert reply["snapshot"]["sequence"] == 1
        assert reply["snapshot"]["executions"] == [
            {"id": queued.pk, "occurrence": 1, "sequence": 1, "state": "queued"},
        ]
        await database_sync_to_async(executions.claim)(
            actor=owner, execution_id=queued.pk, expected_version=1,
        )
        claimed = await _sync(socket, reply["cursor"], 3)
        assert claimed["snapshot"]["executions"][0]["sequence"] == 2
        await database_sync_to_async(Session.objects.filter(session_key=key).delete)()
        await socket.send_json_to({"type": "sync", "cursor": claimed["cursor"], "request": 4})
        closed = await socket.receive_output(timeout=5)
        assert closed["type"] == "websocket.close" and closed["code"] == 4403
        await socket.disconnect()

    async_to_sync(exchange)()


def test_origin_owner_recovery_and_no_mutations(work, settings, django_user_model):
    owner, _, instance_id = work
    _, cookie = _session(owner, settings)
    other = django_user_model.objects.create_superuser(username="other")
    _, other_cookie = _session(other, settings)

    async def exchange():
        for bad in (_socket(instance_id), _socket(instance_id, other_cookie),
                    _socket(instance_id, cookie, b"http://attacker.example"),
                    _socket(instance_id, cookie, b"https://testserver"),
                    _socket(instance_id, cookie, None)):
            assert not (await bad.connect())[0]
            await bad.disconnect()
        socket = _socket(instance_id, cookie)
        assert (await socket.connect())[0]
        await socket.send_json_to({"type": "transition", "outcome": "continue"})
        assert (await socket.receive_output(timeout=5))["code"] == 4400
        await socket.disconnect()
        socket = _socket(instance_id, cookie)
        assert (await socket.connect())[0]
        first = await _sync(socket, None)
        # Even recovering to the same user invalidates the original epoch.
        await database_sync_to_async(recover_owner_locally)(owner_id=owner.pk, expected_epoch=1)
        await socket.send_json_to({"type": "sync", "cursor": first["cursor"], "request": 2})
        assert (await socket.receive_output(timeout=5))["code"] == 4403
        await socket.disconnect()
        new = _socket(instance_id, cookie)
        assert (await new.connect())[0]
        assert (await _sync(new, None))["snapshot"]["owner_epoch"] == 2
        await new.disconnect()

    async_to_sync(exchange)()
    assert WorkflowInstance.objects.get(pk=instance_id).version == 1


def test_missing_execution_event_prevents_projection(work):
    owner, _, instance_id = work
    preview = executions.preview(actor=owner, instance_id=instance_id,
                                 action="fixture.inspect", inputs={"amount": 7})
    queued = executions.queue(actor=owner, instance_id=instance_id,
                              action="fixture.inspect", inputs={"amount": 7},
                              approval_digest=preview["approval_digest"], command_id=uuid4())
    executions.claim(actor=owner, execution_id=queued.pk, expected_version=1)
    # Corrupt only a disposable fixture using raw SQL to bypass immutable ORM.
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM workflows_executionevent WHERE execution_id = %s AND sequence = 1", [queued.pk])
    assert ExecutionEvent.objects.filter(execution=queued).count() == 1
    with pytest.raises(WorkflowConflict):
        monitor.snapshot(actor=owner, instance_id=instance_id)
