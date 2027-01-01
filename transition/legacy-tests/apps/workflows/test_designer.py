"""Advanced graph validation, immutable pins and read-only designer."""

import pytest
from django.core.exceptions import PermissionDenied
from django.test import Client
from django.urls import reverse

from apps.configuration.codec import ConfigurationError
from apps.workflows import definitions, designer
from apps.workflows.models import DesignerLayout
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


def test_owner_boundary_and_archived_editor(setup, django_user_model):
    owner, _, child = setup
    revision = _publish(owner, _graph(child))
    other = django_user_model.objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        designer.describe(actor=other, definition_id=revision.definition_id)

    coordinates = {"fork": [10, 20]}
    DesignerLayout.objects.create(definition_id=revision.definition_id, graph_digest=revision.digest,
                                  coordinates=coordinates)
    client = Client(enforce_csrf_checks=True)
    url = reverse("admin:workflow-designer", args=(revision.definition_id,))
    assert client.get(url).status_code == 302
    client.force_login(owner)
    response = client.get(url)
    assert response.status_code == 200
    assert b"Stored graph" in response.content and b"Move left" not in response.content
    assert b"no-store" in response["Cache-Control"].encode()
    data = designer.describe(actor=owner, definition_id=revision.definition_id)
    assert data["layout"] == coordinates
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
