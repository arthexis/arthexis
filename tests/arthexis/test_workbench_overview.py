"""Workbench presentation must preserve the existing owner and domain boundaries."""

from copy import deepcopy
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.demand import workspace
from apps.demand.models import Issue, IssueLink, Repository
from apps.governance.services import bootstrap_owner
from apps.workflows import definitions, services as workflows
from tests.apps.demand.test_workspace import make_request, setup as workspace_setup  # noqa: F401


pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    user = django_user_model.objects.create_superuser(username="workbench-owner")
    bootstrap_owner(actor=user)
    return user


def test_overview_uses_bounded_local_projection(owner):
    Repository.objects.create(external_id=42, name="fixture/repository")
    c = Client()
    c.force_login(owner)
    with patch("apps.base.templatetags.workbench.workspace.dashboard",
               wraps=workspace.dashboard) as projection:
        response = c.get(reverse("admin:index"))
    projection.assert_called_once_with(actor=owner, limit=5)
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    for label in (b"Local development overview", b"Reserved workstreams", b"0 / 3",
                  b"fixture/repository", b"Stale or unavailable", b"Native model evidence",
                  b"No local demand recorded.", b"No requests need attention based on recorded evidence."):
        assert label in response.content
    assert b'id="nav-sidebar"' in response.content


def test_navigation_available_on_specialized_and_native_views(owner):
    c = Client()
    c.force_login(owner)
    for name in ("admin:demand-workspace", "admin:base_schemageneration_changelist"):
        response = c.get(reverse(name))
        assert response.status_code == 200
        assert b'id="nav-sidebar"' in response.content
        assert b"Development workspace" in response.content
        assert b"Strategic portfolio" in response.content
        assert b"Model evidence" in response.content


def test_unrelated_superuser_never_receives_dashboard_projection(owner, django_user_model):
    c = Client()
    for actor in (None, django_user_model.objects.create_superuser(username="other-admin")):
        if actor:
            c.force_login(actor)
        with patch("apps.base.templatetags.workbench.workspace.dashboard") as projection:
            response = c.get(reverse("admin:index"), follow=True)
        projection.assert_not_called()
        assert b"Local development overview" not in response.content
        assert b"Strategic portfolio" not in response.content


def test_attention_prioritizes_new_confirmed_failure_beyond_inventory_preview(workspace_setup, client):
    actor, schema, routine = workspace_setup
    older = [make_request(workspace_setup, title=f"Routine {n}") for n in range(6)]
    repo = Repository.objects.create(external_id=99, name="fixture/stale", observed_at=None)
    issue = Issue.objects.create(
        repository=repo, provider=repo.provider, external_id=90, number=1,
        title="Fixture issue", state="open", remote_updated_at=timezone.now(),
        observed_at=timezone.now(), payload_digest="0" * 64, poll_generation=0,
    )
    IssueLink.objects.create(demand=older[0][0], issue=issue)

    graph = deepcopy(routine.graph)
    graph["steps"]["review"]["edges"]["reject"] = {"target": "failed"}
    graph["steps"]["failed"] = {"kind": "terminal", "result": "failure"}
    draft = definitions.create_definition(actor=actor, key="failure-flow", graph=graph)
    draft = definitions.review_draft(actor=actor, definition_id=draft.pk, expected_version=1)
    revision = definitions.publish_draft(actor=actor, definition_id=draft.pk, expected_version=draft.version)
    _, workflow_id = make_request((actor, schema, revision), title="New blocked work")
    args = {"actor": actor, "instance_id": workflow_id, "outcome": "reject"}
    preview = workflows.preview_transition(**args)
    workflows.transition(**args, expected_version=preview["version"],
                         expected_subject_version=preview["subject_version"],
                         approval_digest=preview["approval_digest"], command_id=uuid4())

    client.force_login(actor)
    response = client.get(reverse("admin:index"))
    assert response.status_code == 200
    attention = response.content.split(b'<h2 id="wb-attention-title">Needs attention</h2>', 1)[1].split(b"</section>", 1)[0]
    assert attention.index(b"New blocked work") < attention.index(b"Routine 0")
    assert b"Routine 1" not in attention
    assert attention.count(b"<strong>Blocked</strong>") == 1
    assert b"<strong>Stale or unknown evidence</strong>" in attention
    assert b"The current workflow has a recorded failure." in attention
    url = reverse("admin:workflow-monitor", args=(workflow_id,))
    assert f'<a href="{url}">New blocked work</a>'.encode() in attention
    assert client.get(url).status_code == 200

    # A status alone is not proof if the workflow no longer matches its current transition.
    from apps.workflows.models import WorkflowInstance

    WorkflowInstance.objects.filter(pk=workflow_id).update(version=99)
    changed = client.get(reverse("admin:index")).content
    assert b"<strong>Blocked</strong>" not in changed
    assert b"<strong>Evidence unavailable</strong>" in changed
