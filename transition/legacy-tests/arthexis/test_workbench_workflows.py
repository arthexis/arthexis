"""Integrated monitor reads the canonical workflow ledger."""
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from apps.configuration import services as config
from apps.workflows import monitor, services
from apps.workflows.models import WorkflowInstance
from arthexis.workbench_workflows import workflows, workflow_detail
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
    detail = workflow_detail(actor=owner, instance_id=instance_id)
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
    for query in ("scope=all&scope=active", "after_id=1&after_id=0",
                  "next=/", "utm_authority=owner"):
        assert client.get(f"{url}?{query}").status_code == 400
    assert workflows(actor=owner, scope="active", after_id=instance_id)["rows"] == []
    for _ in range(10):
        _advance(owner, instance_id)
    assert workflows(actor=owner, **args)["rows"] == []
    assert workflows(actor=owner, scope="history", after_id=0)["rows"][0]["status"] == "success"
    other = django_user_model.objects.create_superuser(username="unrelated")
    with pytest.raises(PermissionDenied):
        workflows(actor=other, **args)


def test_index_flags_inconsistent_transition_tail(work, client):
    owner, _, instance_id = work
    WorkflowInstance.objects.filter(pk=instance_id).update(version=99)
    row = workflows(actor=owner, scope="all", after_id=0)["rows"][0]
    assert row["tail_conflict"]
    client.force_login(owner)
    assert b"Transition tail mismatch." in client.get(reverse("admin:workbench-workflows")).content


def test_one_evidence_link_per_instance_of_same_workflow(work, client):
    owner, subject, first = work
    second_subject = config.create_record(
        actor=owner, revision_id=subject.revision_id, values={"private": "second"}, relations={},
    )
    second = services.start(
        actor=owner, revision_id=WorkflowInstance.objects.get(pk=first).revision_id,
        subject_id=second_subject.pk, expected_subject_version=1, command_id=uuid4(),
    ).instance_id
    client.force_login(owner)
    response = client.get(reverse("admin:workbench-workflows"), {"scope": "active"})
    assert response.status_code == 200
    html = response.content.decode()
    for instance_id in (first, second):
        target = reverse("admin:workflow-monitor", args=[instance_id])
        assert html.count(f'href="{target}"') == 1
        assert f'<a href="{target}">Inspect evidence for flow #{instance_id}</a>' in html
        detail = client.get(target, {"utm_source": "chatgpt.com"})
        assert detail.status_code == 200
        assert detail.context["title"] == f"flow #{instance_id} · Workflow"

    page = client.get(reverse("admin:workbench-workflows"), {
        "scope": "active", "after_id": first, "utm_source": "chatgpt.com",
    })
    assert page.status_code == 200
    assert [row["id"] for row in page.context["snapshot"]["rows"]] == [second]
