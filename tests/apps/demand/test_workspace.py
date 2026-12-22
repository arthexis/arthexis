"""Workspace services and manual paths; all evidence is fixture-local."""

from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from apps.configuration import services as config
from apps.demand import services as demand, workspace
from apps.demand.models import Dependency, Repository, Reservation, WorkspaceEvent
from apps.events.models import EventEnvelope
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


def version(owner):
    return workspace.dashboard(actor=owner)["version"]


def make_request(setup, *, title=None):
    owner, schema, revision = setup
    values = {} if title is None else {"title": title}
    record = config.create_record(actor=owner, revision_id=schema.pk, values=values, relations={})
    item = demand.create_demand(actor=owner, record_id=record.pk, kind="request")
    started = workflows.start(actor=owner, revision_id=revision.pk, subject_id=record.pk,
                             expected_subject_version=record.version, command_id=uuid4())
    workspace.select_workflow(actor=owner, demand_id=item.pk, workflow_id=started.instance_id,
                              expected_version=version(owner))
    return item, started.instance_id


def reserve(owner, item, reason=""):
    return workspace.reserve(actor=owner, demand_id=item.pk, expected_version=version(owner),
                             command_id=uuid4(), override_reason=reason)


def complete(owner, instance_id):
    preview = workflows.preview_transition(actor=owner, instance_id=instance_id, outcome="approve")
    return workflows.transition(actor=owner, instance_id=instance_id, outcome="approve",
                                expected_version=preview["version"],
                                expected_subject_version=preview["subject_version"],
                                approval_digest=preview["approval_digest"], command_id=uuid4())


def test_capacity_override_release_and_audit(setup):
    owner, _, _ = setup
    assert workspace.dashboard(actor=owner)["limit"] == 3
    items = [make_request(setup)[0] for _ in range(4)]
    reservations = [reserve(owner, item) for item in items[:3]]
    with pytest.raises(demand.DemandConflict):
        reserve(owner, items[3])
    extra = reserve(owner, items[3], "Explicit owner exception")
    snapshot = workspace.dashboard(actor=owner)
    assert snapshot["reserved"] == 4 and snapshot["over_capacity"] == 1
    assert snapshot["provider_admission"] is False
    assert WorkspaceEvent.objects.filter(operation="reservation.acquire").last().evidence["override_reason"] == extra.override_reason
    with pytest.raises(demand.DemandConflict):
        workspace.set_limit(actor=owner, limit=2, expected_version=version(owner))
    workspace.set_limit(actor=owner, limit=2, expected_version=version(owner), reason="Planned reduction")
    workspace.release(actor=owner, reservation_id=reservations[0].pk,
                      expected_version=version(owner), reason="Local coordination complete")
    assert workspace.dashboard(actor=owner)["reserved"] == 3
    assert Reservation.objects.count() == 4
    assert WorkspaceEvent.objects.filter(operation="reservation.release").count() == 1


def test_reservation_retry_stale_version_and_dependency_cycle(setup):
    owner, _, _ = setup
    first, first_workflow = make_request(setup)
    second, _ = make_request(setup)
    workspace.set_dependency(actor=owner, demand_id=second.pk, prerequisite_id=first.pk,
                             active=True, expected_version=version(owner))
    with pytest.raises(demand.DemandConflict):
        workspace.set_dependency(actor=owner, demand_id=first.pk, prerequisite_id=second.pk,
                                 active=True, expected_version=version(owner))
    assert Dependency.objects.count() == 1
    with pytest.raises(demand.DemandConflict):
        reserve(owner, second, "Not an authority to bypass dependencies")
    complete(owner, first_workflow)
    args = {"actor": owner, "demand_id": second.pk, "expected_version": version(owner),
            "command_id": uuid4()}
    receipt = workspace.reserve(**args)
    assert workspace.reserve(**args).pk == receipt.pk
    with pytest.raises(demand.DemandConflict):
        workspace.reserve(**{**args, "command_id": uuid4()})
    with pytest.raises(demand.DemandConflict):
        workspace.reserve(**{**args, "override_reason": "different"})
    assert Reservation.objects.count() == 1
    first.record.refresh_from_db()
    config.update_record(actor=owner, record_id=first.record_id, expected_version=first.record.version,
                         values={}, relations={})
    row = next(row for row in workspace.dashboard(actor=owner)["demands"] if row["id"] == second.pk)
    assert f"prerequisite:{first.pk}" in row["blockers"]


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
    with pytest.raises(PermissionDenied):
        workspace.set_limit(actor=delegate, limit=100, expected_version=1)


def test_transactional_evidence_failure(setup, monkeypatch):
    owner, _, _ = setup
    item, _ = make_request(setup)
    previous = version(owner)
    count = EventEnvelope.objects.filter(event_type="demand.workspace.changed").count()

    def fail(**kwargs):
        raise RuntimeError("outbox unavailable")

    monkeypatch.setattr(workspace, "publish", fail)
    with pytest.raises(RuntimeError):
        reserve(owner, item)
    assert not Reservation.objects.exists()
    assert version(owner) == previous
    assert EventEnvelope.objects.filter(event_type="demand.workspace.changed").count() == count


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
    workspace.set_dependency(actor=owner, demand_id=second.pk, prerequisite_id=first.pk,
                             active=True, expected_version=version(owner))
    workspace.set_dependency(actor=owner, demand_id=third.pk, prerequisite_id=second.pk,
                             active=True, expected_version=version(owner))
    complete(owner, wf1)
    complete(owner, wf2)
    assert next(row for row in workspace.dashboard(actor=owner)["demands"] if row["id"] == third.pk)["ready"]
    config.update_record(actor=owner, record_id=first.record_id, expected_version=1,
                         values={}, relations={})
    with pytest.raises(demand.DemandConflict):
        reserve(owner, third, "Capacity override cannot bypass transitive evidence")


def test_full_capacity_is_not_ready_without_override(setup):
    owner, _, _ = setup
    workspace.set_limit(actor=owner, limit=1, expected_version=version(owner))
    first, _ = make_request(setup)
    second, _ = make_request(setup)
    reserve(owner, first)
    row = next(row for row in workspace.dashboard(actor=owner)["demands"] if row["id"] == second.pk)
    assert not row["ready"] and not row["blockers"]


def test_live_reservation_refresh_receipt_and_historical_retry(setup):
    from datetime import timedelta

    from django.utils import timezone
    from apps.demand import github_work
    from apps.demand.models import Issue, IssueLink

    owner, _, _ = setup
    item, _ = make_request(setup)
    repo = Repository.objects.create(provider=github_work.PROVIDER, external_id=101,
                                     name="fixture/live", status="inventory-only", enabled=False)
    row = {"id": 501, "repository_id": 101, "number": 1, "title": "Work", "state": "open",
           "updated_at": (timezone.now() - timedelta(seconds=30)).replace(microsecond=0).isoformat().replace("+00:00", "Z")}

    def capture(ticket):
        return github_work.reconcile(actor=owner, repository_id=101, document={
            "id": 101, "name": repo.name, "captured_at": timezone.now().isoformat(),
            "issues": [row], "pulls": [], "refresh_id": ticket})

    capture(None)
    IssueLink.objects.create(demand=item, issue=Issue.objects.get(repository=repo))
    args = {"actor": owner, "demand_id": item.pk, "expected_version": version(owner), "command_id": uuid4()}
    with pytest.raises(github_work.WorkRefreshPending):
        workspace.reserve(**args)
    assert not Reservation.objects.exists()
    assert version(owner) == args["expected_version"]
    ticket = github_work.scope(actor=owner, repository_id=101)["refresh_id"]
    current = capture(ticket)
    receipt = workspace.reserve(**args)
    event = WorkspaceEvent.objects.get(operation="reservation.acquire")
    assert event.evidence["github_work"] == [{"repository_id": repo.pk, "digest": current["membership_digest"]}]

    # An unrelated new review invalidates the current cache but not a committed receipt.
    github_work.request_refresh(actor=owner, repository_id=repo.pk, key="another-review")
    assert workspace.reserve(**args).pk == receipt.pk
    with pytest.raises(demand.DemandConflict, match="Command ID reused"):
        workspace.reserve(**{**args, "override_reason": "different"})
    assert github_work.pending_refresh(actor=owner) == [101]
    assert WorkspaceEvent.objects.filter(operation="reservation.acquire").count() == 1


def test_reservation_rejects_scope_change_during_prepare(setup, monkeypatch):
    from apps.demand import github_work, work_admission

    owner, _, _ = setup
    item, _ = make_request(setup)
    scopes = iter(({1: {"issues": {10}, "pulls": set()}}, {}))
    monkeypatch.setattr(work_admission, "demand_scope", lambda _: next(scopes))
    monkeypatch.setattr(github_work, "prepare", lambda **kwargs: None)
    previous = version(owner)
    with pytest.raises(demand.DemandConflict, match="work scope changed"):
        workspace.reserve(actor=owner, demand_id=item.pk, expected_version=previous, command_id=uuid4())
    assert version(owner) == previous
    assert not Reservation.objects.exists()
