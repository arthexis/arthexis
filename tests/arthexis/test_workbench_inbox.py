"""Local inbox uses existing domain evidence and never grants provider authority."""
import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils.html import escape

from apps.configuration.codec import ConfigurationError, canonical_json
from apps.deployments import services
from apps.governance.services import recover_owner_locally
from apps.integrations import operations
from apps.workflows import executions
from apps.workflows.models import Execution
from arthexis.workbench_inbox import inbox
from tests.apps.deployments.test_plans import setup, _prepare, _freeze  # noqa: F401
from tests.apps.demand.test_workspace import make_request, setup as workspace_setup  # noqa: F401
from tests.apps.workflows.test_executions import work, _queue, _claim  # noqa: F401

pytestmark = pytest.mark.django_db


def test_approval_inbox_exact_owner_evidence(setup, client, django_user_model):
    args = _prepare(setup)
    owner = args["actor"]
    plan, _ = _freeze(args)
    params = {"category": "approvals", "after_id": 0}
    expected = inbox(actor=owner, **params)
    assert expected["provider_authority"] is False
    assert [r["id"] for r in expected["rows"]] == [plan.pk]
    assert "standard" not in canonical_json(expected)
    assert operations.call(owner, "arthexis_workbench_inbox", params) == expected
    url = reverse("admin:workbench-inbox")
    assert client.get(url).status_code == 403
    client.force_login(owner)
    response = client.get(url, params)
    assert response.status_code == 200
    assert response.context["snapshot"] == expected
    assert "no-store" in response["Cache-Control"]
    assert client.post(url, params).status_code == 405
    assert client.get(url, {"category": "unknown"}).status_code == 400
    assert client.get(url, {"after_id": -1}).status_code == 400
    assert inbox(actor=owner, category="approvals", after_id=plan.pk)["rows"] == []
    services.approve(actor=owner, plan_id=plan.pk, expected_digest=plan.digest)
    assert inbox(actor=owner, **params)["rows"] == []
    other = django_user_model.objects.create_superuser(username="successor")
    recover_owner_locally(owner_id=other.pk, expected_epoch=1)
    with pytest.raises(PermissionDenied):
        inbox(actor=owner, **params)
    assert client.get(url).status_code == 403
    assert inbox(actor=other, **params)["rows"] == []


def test_execution_inbox_preserves_uncertain(work, client):
    owner, _, _ = work
    row, _ = _queue(work)
    row = _claim(owner, row)
    row = executions._begin_dispatch(actor=owner, execution_id=row.pk,
                                    expected_version=row.version, fence=row.fence)
    row = executions.reconcile(actor=owner, execution_id=row.pk, expected_version=row.version)
    result = inbox(actor=owner, category="executions", after_id=0)
    assert result["rows"][0]["state"] == "uncertain"
    assert result["rows"][0]["reconcile_only"]
    assert not result["rows"][0]["evidence_conflict"]
    client.force_login(owner)
    assert b"Reconcile only; do not replay." in client.get(reverse("admin:workbench-inbox"),
                                                         {"category": "executions"}).content
    row.refresh_from_db()
    assert row.state == "uncertain"
    Execution.objects.filter(pk=row.pk).update(version=row.version + 1)
    assert inbox(actor=owner, category="executions", after_id=0)["rows"][0]["evidence_conflict"]


def test_invalid_cursor_and_work_parity(setup):
    owner, _ = setup
    for cursor in (True, -1, 2**53):
        with pytest.raises(ConfigurationError):
            inbox(actor=owner, category="work", after_id=cursor)
    args = {"category": "work", "after_id": 0}
    assert operations.call(owner, "arthexis_workbench_inbox", args) == inbox(actor=owner, **args)


def test_work_inbox_link_names_identify_requests_and_workflows(workspace_setup, client):
    owner, _, _ = workspace_setup
    fixtures = [
        make_request(workspace_setup, title="  Review <candidate>  "),
        make_request(workspace_setup, title="Check rollout"),
        make_request(workspace_setup),
    ]
    client.force_login(owner)
    url = reverse("admin:workbench-inbox")
    response = client.get(url, {"category": "work"})
    assert response.status_code == 200
    rows = response.context["snapshot"]["rows"]
    assert [(r["workflow_status"], r["step"]) for r in rows] == [("active", "review")] * 3
    assert response.content.count("active · review".encode()) == 3
    assert b">active</a>" not in response.content
    assert b"<candidate>" not in response.content

    for (item, workflow_id), title in zip(fixtures, ["Review <candidate>", "Check rollout", None]):
        request_url = reverse("admin:context-export", args=("demand", item.pk))
        workflow_url = reverse("admin:workflow-monitor", args=(workflow_id,))
        label = escape(title) if title else f"Request #{item.pk}"
        assert f'<a href="{request_url}">{label}</a>'.encode() in response.content
        assert f'<a href="{workflow_url}">request-flow #{workflow_id}</a>'.encode() in response.content
        if title:
            assert f"<div>Request #{item.pk}</div>".encode() in response.content

    after_first = client.get(url, {"after_id": fixtures[0][0].pk})
    assert [r["id"] for r in after_first.context["snapshot"]["rows"]] == [
        item.pk for item, _ in fixtures[1:]
    ]
