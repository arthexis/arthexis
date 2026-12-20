"""Workbench presentation must preserve the existing owner and domain boundaries."""

from copy import deepcopy
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from apps.configuration import services as config
from apps.demand import services as demand, workspace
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
    for label in (b"Development work", b"Reserved workstreams", b"0 / 3",
                  b"fixture/repository", b"Stale or unavailable", b"Native model evidence",
                  b"No local demand recorded.", b"No requests need attention based on recorded evidence."):
        assert label in response.content
    assert b'id="nav-sidebar"' in response.content


def _demand_preview(response):
    return response.content.split(b"<summary>Demand inventory preview</summary>", 1)[1].split(b"</details>", 1)[0]


def test_overview_demand_preview_names_identify_records_and_workflows(workspace_setup, client):
    actor, schema, _ = workspace_setup
    fixtures = [
        make_request(workspace_setup, title="  Review <candidate>  "),
        make_request(workspace_setup, title="Check rollout"),
        make_request(workspace_setup),
    ]
    record = config.create_record(actor=actor, revision_id=schema.pk,
                                  values={"title": "Not yet selected"}, relations={})
    unselected = demand.create_demand(actor=actor, record_id=record.pk, kind="request")
    fifth, fifth_workflow = make_request(workspace_setup, title="Fifth request")
    excluded, excluded_workflow = make_request(workspace_setup, title="Outside preview")

    client.force_login(actor)
    with patch("apps.base.templatetags.workbench.workspace.dashboard",
               wraps=workspace.dashboard) as projection:
        response = client.get(reverse("admin:index"))
    projection.assert_called_once_with(actor=actor, limit=5)
    assert response.status_code == 200
    preview = _demand_preview(response)
    assert preview.count(b"<div>active &middot; review</div>") == 4
    assert b">active</a>" not in preview
    assert b"<candidate>" not in preview

    positions = []
    for (item, workflow_id), title in zip(
        fixtures, ["Review <candidate>", "Check rollout", None]
    ):
        request_url = reverse("admin:context-export", args=("demand", item.pk))
        workflow_url = reverse("admin:workflow-monitor", args=(workflow_id,))
        label = escape(title) if title else f"Request #{item.pk}"
        request_link = f'<a href="{request_url}">{label}</a>'.encode()
        positions.append(preview.index(request_link))
        row = next(row for row in preview.split(b"<tr>") if request_link in row)
        assert f'<a href="{workflow_url}">request-flow #{workflow_id}</a>'.encode() in row
        assert b"<div>active &middot; review</div>" in row
        if title:
            assert f'<div class="wb-muted">Request #{item.pk}</div>'.encode() in row

    unselected_url = reverse("admin:context-export", args=("demand", unselected.pk))
    unselected_link = f'<a href="{unselected_url}">Not yet selected</a>'.encode()
    positions.append(preview.index(unselected_link))
    row = next(row for row in preview.split(b"<tr>") if unselected_link in row)
    assert row.count(b"<a ") == 1
    assert b"<div>unselected</div>" in row

    fifth_url = reverse("admin:context-export", args=("demand", fifth.pk))
    fifth_link = f'<a href="{fifth_url}">Fifth request</a>'.encode()
    positions.append(preview.index(fifth_link))
    fifth_row = next(row for row in preview.split(b"<tr>") if fifth_link in row)
    fifth_workflow_url = reverse("admin:workflow-monitor", args=(fifth_workflow,))
    assert f'<a href="{fifth_workflow_url}">request-flow #{fifth_workflow}</a>'.encode() in fifth_row
    assert positions == sorted(positions)
    assert reverse("admin:context-export", args=("demand", excluded.pk)).encode() not in preview
    assert reverse("admin:workflow-monitor", args=(excluded_workflow,)).encode() not in preview


def test_overview_demand_preview_uses_workflow_id_if_definition_name_unavailable(workspace_setup, client):
    actor, _, _ = workspace_setup
    _, workflow_id = make_request(workspace_setup)
    snapshot = workspace.dashboard(actor=actor, limit=5)
    # Valid definitions always have a key; simulate missing display data at the
    # projection boundary without constructing an invalid persisted definition.
    snapshot["demands"][0]["workflow_definition"] = None

    client.force_login(actor)
    with patch("apps.base.templatetags.workbench.workspace.dashboard", return_value=snapshot):
        response = client.get(reverse("admin:index"))
    assert response.status_code == 200
    preview = _demand_preview(response)
    workflow_url = reverse("admin:workflow-monitor", args=(workflow_id,))
    assert f'<a href="{workflow_url}">Workflow #{workflow_id}</a>'.encode() in preview
    assert b"<div>active &middot; review</div>" in preview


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
        assert b"Development work" not in response.content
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
    assert b"<details><summary>Stale or unknown local request evidence</summary>" in attention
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
