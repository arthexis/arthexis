"""Integrated monitor reads the canonical workflow ledger."""
import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from apps.integrations import operations
from apps.workflows import monitor
from apps.workflows.models import WorkflowInstance
from arthexis.workbench_workflows import workflows
from tests.apps.workflows.test_monitor import work, _advance  # noqa: F401

pytestmark = pytest.mark.django_db(transaction=True)


def test_index_and_verified_detail_parity(work, client, django_user_model):
    owner, _, instance_id = work
    args = {"scope": "active", "after_id": 0}
    data = workflows(actor=owner, **args)
    assert len(data["rows"]) == 1
    row = data["rows"][0]
    assert row["id"] == instance_id
    assert row["step"] == "step-0" and not row["tail_conflict"]
    assert not data["provider_authority"]
    assert operations.call(owner, "arthexis_workbench_workflows", args) == data
    detail = operations.call(owner, "arthexis_workbench_workflow_detail", {"instance_id": instance_id})
    assert detail == monitor.snapshot(actor=owner, instance_id=instance_id)
    assert "never-render-this" not in str(detail)
    url = reverse("admin:workbench-workflows")
    assert client.get(url).status_code == 302
    client.force_login(owner)
    response = client.get(url, args)
    assert response.status_code == 200
    assert response.context["snapshot"] == data
    assert "no-store" in response["Cache-Control"]
    assert client.post(url).status_code == 405
    assert client.get(url, {"scope": "wrong"}).status_code == 400
    assert client.get(url, {"after_id": -1}).status_code == 400
    assert workflows(actor=owner, scope="active", after_id=instance_id)["rows"] == []
    for _ in range(10):
        _advance(owner, instance_id)
    assert workflows(actor=owner, **args)["rows"] == []
    assert workflows(actor=owner, scope="history", after_id=0)["rows"][0]["status"] == "success"
    other = django_user_model.objects.create_superuser(username="unrelated")
    with pytest.raises(PermissionDenied):
        workflows(actor=other, **args)


def test_index_flags_inconsistent_transition_tail(work):
    owner, _, instance_id = work
    WorkflowInstance.objects.filter(pk=instance_id).update(version=99)
    row = workflows(actor=owner, scope="all", after_id=0)["rows"][0]
    assert row["tail_conflict"]
