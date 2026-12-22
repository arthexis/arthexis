"""Advanced graph validation, simulation, immutable pins and manual designer."""

from copy import deepcopy
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.test import Client
from django.urls import reverse

from apps.configuration.codec import ConfigurationError, dumps
from apps.events.models import EventEnvelope
from apps.workflows import definitions, designer, services
from apps.workflows.models import ActionIntent, SimulationReceipt, WorkflowInstance
from tests.apps.workflows.test_services import setup

pytestmark = pytest.mark.django_db


def _graph(child):
    pin = {"id": child.pk, "digest": child.digest}
    routes = {result: {"target": target} for result, target in (
        ("success", "loop"), ("failure", "failed"), ("cancelled", "cancelled"),
    )}
    loop_routes = {result: {"target": target} for result, target in (
        ("success", "sub"), ("failure", "failed"), ("cancelled", "cancelled"),
    )}
    sub_routes = {result: {"target": target} for result, target in (
        ("success", "done"), ("failure", "failed"), ("cancelled", "cancelled"),
    )}
    return {"schema_version": 2, "subject": child.graph["subject"], "start": "fork", "steps": {
        "fork": {"kind": "fork", "branches": {"alpha": pin, "beta": pin}, "join": "join"},
        "join": {"kind": "join", "fork": "fork", "edges": routes},
        "loop": {"kind": "loop", "revision": pin, "count": 2, "edges": loop_routes},
        "sub": {"kind": "subworkflow", "revision": pin, "edges": sub_routes},
        "done": {"kind": "terminal", "result": "success"},
        "failed": {"kind": "terminal", "result": "failure"},
        "cancelled": {"kind": "terminal", "result": "cancelled"},
    }}


def _publish(owner, graph, key="advanced"):
    row = definitions.create_definition(actor=owner, key=key, graph=graph)
    row = definitions.review_draft(actor=owner, definition_id=row.pk, expected_version=row.version)
    return definitions.publish_draft(actor=owner, definition_id=row.pk, expected_version=row.version)


def _choices():
    return {token + "/" + step: outcome for token in ("fork:alpha", "fork:beta", "loop:1", "loop:2", "sub:1")
            for step, outcome in (("review", "approve"), ("wait", "continue"))}


def _simulate(setup, revision, choices, command=None):
    owner, subject, _ = setup
    return designer.simulate(actor=owner, revision_id=revision.pk, subject_id=subject.pk,
                             expected_subject_version=subject.version, choices=choices,
                             command_id=command or uuid4())


def test_parallel_join_bounded_loop_pinned_child_and_no_effect_replay(setup):
    owner, subject, child = setup
    revision = _publish(owner, _graph(child))
    assert list(revision.child_pins.values_list("child_id", flat=True)) == [child.pk]
    # Publish a newer child: the parent still uses the original exact pin.
    definition = child.definition
    newer = deepcopy(child.graph)
    newer["steps"]["review"]["edges"]["approve"]["target"] = "failed"
    newer["steps"]["review"]["edges"]["approve"]["guard"]["equals"] = False
    # Keep the old wait reachable via a new explicitly named route.
    newer["steps"]["review"]["edges"]["later"] = {"target": "wait"}
    draft = definitions.save_draft(actor=owner, definition_id=definition.pk,
                                   expected_version=definition.version, graph=newer)
    draft = definitions.review_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    assert definitions.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version).pk != child.pk
    key = uuid4()
    receipt = _simulate(setup, revision, _choices(), key)
    assert receipt.result["status"] == "success"
    assert receipt.result["trace"].count(["root", "join", "success"]) == 1
    assert ["loop:2", "review", "@start"] in receipt.result["trace"]
    assert _simulate(setup, revision, _choices(), key).pk == receipt.pk
    assert designer.replay(actor=owner, receipt_id=receipt.pk)["result"] == receipt.result
    assert EventEnvelope.objects.filter(event_type="workflow.simulated").count() == 1
    with pytest.raises(ConfigurationError):
        _simulate(setup, revision, {"fork:alpha/review": "@cancel"}, key)
    assert not WorkflowInstance.objects.exists() and not ActionIntent.objects.exists()


def test_cancellation_and_subworkflow_failure(setup):
    owner, _, child = setup
    revision = _publish(owner, _graph(child))
    cancelled = _simulate(setup, revision, {"fork:alpha/review": "@cancel"})
    assert cancelled.result["status"] == "cancelled"
    assert ["fork:beta", "review", "@sibling-cancel"] in cancelled.result["trace"]
    assert cancelled.result["trace"].count(["root", "join", "cancelled"]) == 1
    choices = _choices()
    choices.pop("sub:1/wait")
    choices["sub:1/review"] = "reject"
    failed = _simulate(setup, revision, choices)
    assert failed.result["status"] == "failure"
    assert ["root", "sub", "failure"] in failed.result["trace"]
    with pytest.raises(ConfigurationError):
        _simulate(setup, revision, {"fork:alpha/review": "@cancel", "fork:beta/review": "approve"})


@pytest.mark.parametrize("defect", ["cycle", "unreachable", "join", "bypass", "pin", "loop", "route"])
def test_invalid_advanced_graph(setup, defect):
    owner, _, child = setup
    graph = _graph(child)
    if defect == "cycle":
        graph["steps"]["sub"]["edges"]["success"]["target"] = "fork"
    elif defect == "unreachable":
        graph["steps"]["orphan"] = {"kind": "terminal", "result": "success"}
    elif defect == "join":
        graph["steps"]["join"]["fork"] = "loop"
    elif defect == "bypass":
        graph["steps"]["sub"]["edges"]["success"]["target"] = "join"
    elif defect == "pin":
        graph["steps"]["sub"]["revision"] = {"id": child.pk, "digest": "0" * 64}
    elif defect == "loop":
        graph["steps"]["loop"]["count"] = 9
    else:
        del graph["steps"]["join"]["edges"]["cancelled"]
    with pytest.raises(ConfigurationError):
        definitions.create_definition(actor=owner, key="invalid", graph=graph)


def test_layout_roundtrip_review_and_semantic_diff(setup):
    owner, _, child = setup
    graph = _graph(child)
    row = definitions.create_definition(actor=owner, key="advanced", graph=graph)
    row = designer.save_document(actor=owner, definition_id=row.pk, expected_version=row.version,
                                document=dumps(graph, format="yaml"), format="yaml")
    row = definitions.review_draft(actor=owner, definition_id=row.pk, expected_version=row.version)
    before = designer.describe(actor=owner, definition_id=row.pk)
    layout = designer.save_layout(actor=owner, definition_id=row.pk, expected_digest=before["digest"],
                                  expected_version=0, coordinates={"fork": [40, 60]})
    after = designer.describe(actor=owner, definition_id=row.pk)
    assert after["reviewed"] and before["version"] == after["version"]
    assert after["digest"] == before["digest"] and after["layout_version"] == layout.version
    with pytest.raises(ConfigurationError):
        designer.save_layout(actor=owner, definition_id=row.pk, expected_digest=before["digest"],
                             expected_version=0, coordinates={})
    revision = definitions.publish_draft(actor=owner, definition_id=row.pk, expected_version=row.version)
    assert revision.digest == before["digest"]
    row.refresh_from_db()
    graph["steps"]["loop"]["count"] = 3
    designer.save_document(actor=owner, definition_id=row.pk, expected_version=row.version,
                           document=dumps(graph))
    delta = designer.semantic_diff(actor=owner, definition_id=row.pk, revision_number=1)
    assert delta["changed"] == ["loop"] and delta["before"] != delta["after"]


def test_owner_boundary_transaction_and_manual_editor(setup, django_user_model, monkeypatch):
    owner, _, child = setup
    revision = _publish(owner, _graph(child))
    other = django_user_model.objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        designer.describe(actor=other, definition_id=revision.definition_id)

    def fail(**kwargs):
        raise RuntimeError("outbox unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(designer, "publish", fail)
        with pytest.raises(RuntimeError):
            _simulate(setup, revision, _choices())
    assert not SimulationReceipt.objects.exists()
    client = Client(enforce_csrf_checks=True)
    url = reverse("admin:workflow-designer", args=(revision.definition_id,))
    assert client.get(url).status_code == 302
    client.force_login(owner)
    response = client.get(url)
    assert response.status_code == 200
    assert b"Stored graph" in response.content and b"Move left" not in response.content
    assert b"no-store" in response["Cache-Control"].encode()
    data = designer.describe(actor=owner, definition_id=revision.definition_id)
    form = {"operation": "layout", "expected_version": "0", "expected_digest": data["digest"],
            "coordinates": '{"fork":[20,40]}'}
    assert client.post(url, form).status_code == 403
    form["csrfmiddlewaretoken"] = client.cookies["csrftoken"].value
    for operation in ("document", "layout", "review", "publish", "simulate", "start", "diff"):
        assert client.post(url, {**form, "operation": operation}).status_code == 410
    archive = reverse("admin:workflow-designer-index")
    assert b"Create validated draft" not in client.get(archive).content
    assert client.post(archive, form).status_code == 410
    assert designer.describe(actor=owner, definition_id=revision.definition_id) == data


def test_owner_recovery_invalidates_designer_review(setup, django_user_model):
    from apps.governance.services import recover_owner_locally

    owner, _, child = setup
    row = definitions.create_definition(actor=owner, key="advanced", graph=_graph(child))
    row = definitions.review_draft(actor=owner, definition_id=row.pk, expected_version=row.version)
    replacement = django_user_model.objects.create_superuser(username="replacement")
    recover_owner_locally(owner_id=replacement.pk, expected_epoch=1)
    assert not designer.describe(actor=replacement, definition_id=row.pk)["reviewed"]
    with pytest.raises(ConfigurationError):
        definitions.publish_draft(actor=replacement, definition_id=row.pk, expected_version=row.version)
