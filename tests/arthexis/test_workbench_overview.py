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
    with patch("apps.base.templatetags.workbench.workspace.repository_preview",
               wraps=workspace.repository_preview) as projection:
        response = c.get(reverse("admin:index"))
    projection.assert_called_once_with(actor=owner, limit=5)
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    for label in (b"Repository coordination", b"Release trains", b"Dependencies",
                  b"fixture/repository", b"Stale or unavailable", b"Native model evidence"):
        assert label in response.content
    for retired in (b"Reserved workstreams", b"Demand inventory preview", b"Needs attention",
                    b"Reviewed priority suggestions", b"Manual coordination"):
        assert retired not in response.content
    assert b'id="nav-sidebar"' in response.content


def test_workspace_archive_keeps_escaped_evidence_and_workflow_links(workspace_setup, client):
    actor, _, _ = workspace_setup
    item, workflow_id = make_request(workspace_setup, title="Review <candidate>")
    client.force_login(actor)
    assert b"candidate" not in client.get(reverse("admin:index")).content
    response = client.get(reverse("admin:demand-workspace"))
    assert response.status_code == 200
    assert b"Review &lt;candidate&gt;" in response.content
    assert reverse("admin:context-export", args=("demand", item.pk)).encode() in response.content
    assert reverse("admin:workflow-monitor", args=(workflow_id,)).encode() in response.content
    assert b"Ready for reservation" not in response.content


def test_navigation_available_on_specialized_and_native_views(owner):
    c = Client()
    c.force_login(owner)
    for name in ("admin:demand-workspace", "admin:base_schemageneration_changelist"):
        response = c.get(reverse(name))
        assert response.status_code == 200
        assert b'id="nav-sidebar"' in response.content
        assert b"Repository and demand history" in response.content
        assert b"Strategic portfolio" in response.content
        assert b"Model evidence" in response.content


def test_unrelated_superuser_never_receives_dashboard_projection(owner, django_user_model):
    c = Client()
    for actor in (None, django_user_model.objects.create_superuser(username="other-admin")):
        if actor:
            c.force_login(actor)
        with patch("apps.base.templatetags.workbench.workspace.repository_preview") as projection:
            response = c.get(reverse("admin:index"), follow=True)
        projection.assert_not_called()
        assert b"Repository coordination" not in response.content
        assert b"Strategic portfolio" not in response.content


def test_attention_evidence_stays_off_dashboard(workspace_setup, client):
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
    assert b"New blocked work" not in response.content
    assert b"Needs attention" not in response.content
    from apps.demand.attention import overview_attention
    rows = overview_attention(actor=actor)
    assert any(r["status"] == "Blocked" and r["workflow_id"] == workflow_id for r in rows)
    assert client.get(reverse("admin:workflow-monitor", args=(workflow_id,))).status_code == 200
    from apps.workflows.models import WorkflowInstance
    WorkflowInstance.objects.filter(pk=workflow_id).update(version=99)
    assert not any(r["status"] == "Blocked" for r in overview_attention(actor=actor))
