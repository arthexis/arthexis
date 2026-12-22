"""Workspace services and manual paths; all evidence is fixture-local."""

from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from apps.configuration import services as config
from apps.demand import services as demand, workspace
from apps.demand.models import Dependency, Repository, WorkspacePolicy
from tests.apps.demand.legacy_workspace import reserve, select
from apps.governance.services import bootstrap_owner
from apps.workflows import definitions, services as workflows

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup(django_user_model):
    owner = django_user_model.objects.create_superuser(username="workspace-owner")
    bootstrap_owner(actor=owner)
    schema = config.create_definition(actor=owner, key="request",
        document={"schema_version": 1, "kind": "record",
                  "fields": [{"id": "title", "type": "string"}]})
    schema = config.review_draft(actor=owner, definition_id=schema.pk, expected_version=1)
    schema = config.publish_draft(actor=owner, definition_id=schema.pk, expected_version=schema.version)
    graph = {"schema_version": 1, "subject": {"definition": "request", "revision": 1},
             "start": "review", "steps": {
                 "review": {"kind": "decision", "edges": {"approve": {"target": "done"}}},
                 "done": {"kind": "terminal", "result": "success"},
             }}
    draft = definitions.create_definition(actor=owner, key="request-flow", graph=graph)
    draft = definitions.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    revision = definitions.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    return owner, schema, revision


def make_request(setup, *, title=None):
    owner, schema, revision = setup
    values = {} if title is None else {"title": title}
    record = config.create_record(actor=owner, revision_id=schema.pk, values=values, relations={})
    item = demand.create_demand(actor=owner, record_id=record.pk, kind="request")
    started = workflows.start(actor=owner, revision_id=revision.pk, subject_id=record.pk,
                             expected_subject_version=record.version, command_id=uuid4())
    select(item, started.instance_id)
    return item, started.instance_id


def complete(owner, instance_id):
    preview = workflows.preview_transition(actor=owner, instance_id=instance_id, outcome="approve")
    return workflows.transition(actor=owner, instance_id=instance_id, outcome="approve",
                                expected_version=preview["version"],
                                expected_subject_version=preview["subject_version"],
                                approval_digest=preview["approval_digest"], command_id=uuid4())


def test_paginated_repositories_and_owner_boundary(setup, django_user_model):
    owner, _, _ = setup
    Repository.objects.bulk_create([
        Repository(external_id=index, name=f"fixture/repo-{index}") for index in range(1, 206)
    ])
    cursor, observed = 0, []
    while True:
        page = workspace.dashboard(actor=owner, repository_after_id=cursor, limit=50)
        observed.extend(row["external_id"] for row in page["repositories"])
        assert all(row["stale"] for row in page["repositories"])
        if page["repository_next_cursor"] is None:
            break
        cursor = page["repository_next_cursor"]
    assert observed == list(range(1, 206))
    delegate = django_user_model.objects.create_user(username="delegate")
    with pytest.raises(PermissionDenied):
        workspace.dashboard(actor=delegate)


def test_manual_dashboard_uses_owner_and_csrf(setup, django_user_model):
    from django.test import Client

    owner, _, _ = setup
    client = Client(enforce_csrf_checks=True)
    url = reverse("admin:demand-workspace")
    assert client.get(url).status_code == 302
    delegate = django_user_model.objects.create_user(username="other")
    client.force_login(delegate)
    assert client.get(url).status_code == 403
    client.force_login(owner)
    page = client.get(url)
    assert page.status_code == 200 and b"Capacity:" not in page.content
    data = {"operation": "limit", "expected_version": "1", "limit": "2"}
    assert client.post(url, data).status_code == 403
    data["csrfmiddlewaretoken"] = client.cookies["csrftoken"].value
    for operation in ("limit", "reserve", "release", "select", "dependency"):
        assert client.post(url, {**data, "operation": operation}).status_code == 410
    assert workspace.dashboard(actor=owner)["limit"] == 3


def test_transitive_prerequisite_completion_is_current(setup):
    owner, _, _ = setup
    first, wf1 = make_request(setup)
    second, wf2 = make_request(setup)
    third, _ = make_request(setup)
    Dependency.objects.create(demand=second, prerequisite=first)
    Dependency.objects.create(demand=third, prerequisite=second)
    complete(owner, wf1)
    complete(owner, wf2)
    assert next(row for row in workspace.dashboard(actor=owner)["demands"] if row["id"] == third.pk)["ready"]
    config.update_record(actor=owner, record_id=first.record_id, expected_version=1,
                         values={}, relations={})
    assert not next(row for row in workspace.dashboard(actor=owner)["demands"] if row["id"] == third.pk)["ready"]


def test_full_capacity_is_not_ready_without_override(setup):
    owner, _, _ = setup
    WorkspacePolicy.objects.create(pk=1, limit=1)
    first, _ = make_request(setup)
    second, _ = make_request(setup)
    reserve(first)
    row = next(row for row in workspace.dashboard(actor=owner)["demands"] if row["id"] == second.pk)
    assert not row["ready"] and not row["blockers"]
