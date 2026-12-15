"""Controlled provider fixture admission and reconciliation; no external effects."""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration import services as config
from apps.configuration.codec import ConfigurationError, canonical_json
from apps.demand import changes, services as demand, workspace
from apps.demand.change_fixtures import FixturePull
from apps.demand.fixture_provider import FixtureSource, Page
from apps.demand.models import Issue, PackageDecision, Repository, Reservation
from apps.governance.services import bootstrap_owner, recover_owner_locally
from apps.workflows import definitions, dispatch, dispatch_provider, executions, services
from apps.workflows.definitions import WorkflowConflict
from apps.workflows.models import DispatchFixtureJob, DispatchFixtureReceipt, Execution, WorkflowInstance
from tests.apps.demand.test_changes import payload

pytestmark = pytest.mark.django_db(transaction=True)
GITHUB = "fixture.github.dispatch"
AGENTOPS = "fixture.agentops.submit"


@pytest.fixture
def setup(django_user_model):
    owner = django_user_model.objects.create_superuser(username="dispatch-owner")
    bootstrap_owner(actor=owner)
    repo = demand.register_repository(actor=owner, external_id=11, name="example/dispatch")
    demand.poll(actor=owner, external_id=11, expected_version=repo.version, source=FixtureSource(
        11, repo.name, (Page(({"id": 801, "repository_id": 11, "number": 7,
                             "title": "Fixture work", "state": "open",
                             "updated_at": "2026-01-01T00:00:00Z"},)),),
    ))
    issue = Issue.objects.get()
    pull = changes.observe_pull(actor=owner, source=FixturePull(
        uuid4(), canonical_json(payload(state="open")),
    )).pull
    draft = config.create_definition(actor=owner, key="dispatch-work",
        document={"schema_version": 1, "kind": "record", "fields": []})
    draft = config.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    schema = config.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    graph = {"schema_version": 1, "subject": {"definition": "dispatch-work", "revision": 1},
             "start": "wait", "steps": {
                 "wait": {"kind": "wait", "edges": {"continue": {"target": "done"}}},
                 "done": {"kind": "terminal", "result": "success"},
             }}
    draft = definitions.create_definition(actor=owner, key="dispatch-flow", graph=graph)
    draft = definitions.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    revision = definitions.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    return owner, schema, revision, issue, pull


def _work(setup):
    owner, schema, revision, issue, pull = setup

    def record():
        return config.create_record(actor=owner, revision_id=schema.pk, values={}, relations={})

    subject = record()
    item = demand.create_demand(actor=owner, record_id=subject.pk, kind="request")
    demand.link_issue(actor=owner, demand_id=item.pk, issue_id=issue.pk)
    started = services.start(actor=owner, revision_id=revision.pk, subject_id=subject.pk,
                             expected_subject_version=1, command_id=uuid4())
    workspace.select_workflow(actor=owner, demand_id=item.pk, workflow_id=started.instance_id,
                              expected_version=workspace.dashboard(actor=owner)["version"])
    reservation = workspace.reserve(actor=owner, demand_id=item.pk,
        expected_version=workspace.dashboard(actor=owner)["version"], command_id=uuid4())
    package = changes.create_package(actor=owner, demand_id=item.pk, record_id=record().pk)
    line = changes.add_line(actor=owner, package_id=package.pk, expected_version=1, record_id=record().pk)
    changes.link_pull(actor=owner, package_id=package.pk, expected_version=2,
                      line_id=line.pk, pull_id=pull.pk)
    view = changes.preview(actor=owner, package_id=package.pk)
    changes.review(actor=owner, package_id=package.pk, expected_version=view["version"],
                   approval_digest=view["approval_digest"])
    return {"actor": owner, "instance_id": started.instance_id, "package_id": package.pk,
            "issue_id": issue.pk, "pull_id": pull.pk}, reservation


def _stamp(seconds=0):
    return (timezone.now() - timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")


def _queued(work, action=AGENTOPS, destination="fixture-agentops-coordinated", stamp=None):
    args, _ = work
    actor, instance_id = args["actor"], args["instance_id"]
    inputs = dispatch.prepare(**args, action=action, frozen_utc=stamp or _stamp(), destination=destination,
                              **({"execution_mode": "automatic"} if action == AGENTOPS else {}))
    preview = executions.preview(actor=actor, instance_id=instance_id, action=action, inputs=inputs)
    queue_args = dict(actor=actor, instance_id=instance_id, action=action, inputs=inputs,
                      approval_digest=preview["approval_digest"], command_id=uuid4())
    return executions.queue(**queue_args), queue_args


def _claim(owner, execution):
    return executions.claim(actor=owner, execution_id=execution.pk, expected_version=execution.version)


def _launch(owner, execution):
    claimed = _claim(owner, execution)
    return executions.dispatch(actor=owner, execution_id=claimed.pk,
                               expected_version=claimed.version, fence=claimed.fence)


def _reconcile(owner, execution):
    return executions.reconcile(actor=owner, execution_id=execution.pk, expected_version=execution.version)


def _report(execution, sequence, state, heartbeat=False):
    return dispatch_provider.advance_fixture(invocation_id=execution.intent.invocation_id,
        expected_sequence=sequence, state=state, heartbeat=heartbeat)


@pytest.mark.parametrize("action,destination,mode", [
    (GITHUB, "fixture-github-runner", "native"),
    (AGENTOPS, "fixture-agentops-coordinated", "watchtower-coordinated"),
    (AGENTOPS, "fixture-agentops-owner", "node-owner"),
])
def test_accepted_running_terminal_are_distinct(setup, action, destination, mode):
    owner = setup[0]
    work = _work(setup)
    queued, args = _queued(work, action, destination)
    assert executions.queue(**args).pk == queued.pk
    assert queued.intent.inputs["head"] == setup[4].latest.payload["head"]
    assert queued.intent.inputs["external_issue_id"] == 801
    accepted = _launch(owner, queued)
    assert accepted.state == "accepted"
    assert accepted.history.last().evidence["mode"] == mode
    assert _reconcile(owner, accepted).version == accepted.version
    with pytest.raises(WorkflowConflict):
        services.preview_transition(actor=owner, instance_id=queued.intent.instance_id, outcome="continue")
    _report(accepted, 1, "running")
    running = _reconcile(owner, accepted)
    assert running.state == "running"
    _report(running, 2, "running", heartbeat=True)
    beat = _reconcile(owner, running)
    assert beat.state == "running" and beat.history.last().evidence["heartbeat"]
    assert WorkflowInstance.objects.get(pk=queued.intent.instance_id).version == 1
    _report(beat, 3, "succeeded")
    done = _reconcile(owner, beat)
    assert done.state == "succeeded" and done.history.last().evidence["deployment_verified"] is False
    assert PackageDecision.objects.filter(kind="accepted").count() == 0
    assert Reservation.objects.filter(released_at__isnull=True).count() == 1
    assert services.preview_transition(actor=owner, instance_id=queued.intent.instance_id,
                                       outcome="continue")["execution"]["state"] == "succeeded"


def test_provider_denial_and_capacity_independent_of_procedural_slots(setup):
    owner = setup[0]
    denied, _ = _queued(_work(setup), destination="fixture-agentops-denied")
    failed = _launch(owner, denied)
    assert failed.state == "failed"
    assert failed.history.last().evidence["reason"] == "provider-denied"
    first, _ = _queued(_work(setup))
    second, _ = _queued(_work(setup), stamp=_stamp(1))
    active = _launch(owner, first)
    blocked = _launch(owner, second)
    assert active.state == "accepted" and blocked.state == "failed"
    assert blocked.history.last().evidence["reason"] == "provider-capacity"
    assert workspace.dashboard(actor=owner)["reserved"] == 3
    assert DispatchFixtureJob.objects.filter(admitted=True).count() == 1


def test_duplicate_assignment_after_terminal_is_not_redispatched(setup):
    owner = setup[0]
    frozen = _stamp()
    one, _ = _queued(_work(setup), stamp=frozen)
    two, _ = _queued(_work(setup), stamp=frozen)
    active = _launch(owner, one)
    _report(active, 1, "running")
    _report(active, 2, "succeeded")
    assert _reconcile(owner, active).state == "succeeded"
    rejected = _launch(owner, two)
    assert rejected.state == "failed"
    assert rejected.history.last().evidence["reason"] == "duplicate-assignment"
    assert DispatchFixtureJob.objects.filter(admitted=True).count() == 1


def test_missing_receipt_after_possible_delivery_is_never_replayed(setup, monkeypatch):
    owner = setup[0]
    queued, _ = _queued(_work(setup))
    claimed = _claim(owner, queued)
    admitted = executions._begin_dispatch(actor=owner, execution_id=claimed.pk,
        expected_version=claimed.version, fence=claimed.fence)
    unknown = _reconcile(owner, admitted)
    assert unknown.state == "uncertain"
    with pytest.raises(WorkflowConflict):
        _claim(owner, unknown)
    with pytest.raises(WorkflowConflict):
        executions.dispatch(actor=owner, execution_id=unknown.pk,
                            expected_version=unknown.version, fence=unknown.fence)
    assert not DispatchFixtureJob.objects.exists()
    # Simulate a delayed effect already admitted, not a second dispatch call.
    dispatch_provider.execute(admitted.intent, admitted.fence)
    recovered = _reconcile(owner, unknown)
    assert recovered.state == "accepted"
    previous = dispatch_provider.observe(recovered.intent.invocation_id)
    _report(recovered, 1, "running")
    running = _reconcile(owner, recovered)
    with monkeypatch.context() as patch:
        patch.setattr(dispatch_provider, "observe", lambda _: previous)
        uncertain = _reconcile(owner, running)
    assert uncertain.state == "uncertain"
    assert _reconcile(owner, uncertain).state == "running"
    assert DispatchFixtureJob.objects.count() == 1


def test_lost_response_cancellation_and_recovery(setup, django_user_model, monkeypatch):
    owner = setup[0]
    queued, _ = _queued(_work(setup))
    original = dispatch_provider.execute

    def lost(intent, fence):
        original(intent, fence)
        raise RuntimeError("lost provider response")

    monkeypatch.setattr(dispatch_provider, "execute", lost)
    active = _launch(owner, queued)
    assert active.state == "accepted"
    unknown = executions.cancel(actor=owner, execution_id=active.pk, expected_version=active.version)
    assert unknown.state == "uncertain"
    replacement = django_user_model.objects.create_superuser(username="new-owner")
    recover_owner_locally(owner_id=replacement.pk, expected_epoch=1)
    with pytest.raises(PermissionDenied):
        _reconcile(owner, unknown)
    assert _reconcile(replacement, unknown).state == "accepted"
    assert DispatchFixtureJob.objects.count() == 1


def test_stale_package_scope_and_reservation_block_before_delivery(setup):
    owner = setup[0]
    first = _work(setup)
    queued, args = _queued(first)
    with pytest.raises(WorkflowConflict):
        executions.preview(actor=owner, instance_id=args["instance_id"], action=args["action"],
                           inputs={**args["inputs"], "head": "f" * 40})
    claimed = _claim(owner, queued)
    workspace.release(actor=owner, reservation_id=first[1].pk,
                      expected_version=workspace.dashboard(actor=owner)["version"], reason="Stop")
    with pytest.raises(WorkflowConflict):
        executions.dispatch(actor=owner, execution_id=claimed.pk,
                            expected_version=claimed.version, fence=claimed.fence)
    second, _ = _queued(_work(setup))
    claimed = _claim(owner, second)
    repo = Repository.objects.get(external_id=11)
    demand.disable_repository(actor=owner, external_id=11, expected_version=repo.version)
    with pytest.raises(ConfigurationError):
        executions.dispatch(actor=owner, execution_id=claimed.pk,
                            expected_version=claimed.version, fence=claimed.fence)
    assert not DispatchFixtureJob.objects.exists()
    assert Execution.objects.filter(state="claimed").count() == 2


def test_provider_requires_committed_exact_fence(setup):
    owner = setup[0]
    queued, _ = _queued(_work(setup))
    claimed = _claim(owner, queued)
    with pytest.raises(ValueError):
        dispatch_provider.execute(claimed.intent, claimed.fence)
    admitted = executions._begin_dispatch(actor=owner, execution_id=claimed.pk,
        expected_version=claimed.version, fence=claimed.fence)
    with pytest.raises(ValueError):
        dispatch_provider.execute(admitted.intent, admitted.fence + 1)
    assert not DispatchFixtureReceipt.objects.exists()


def test_releasing_local_reservation_does_not_release_provider_capacity(setup):
    owner = setup[0]
    first = _work(setup)
    queued, _ = _queued(first)
    active = _launch(owner, queued)
    workspace.release(actor=owner, reservation_id=first[1].pk,
                      expected_version=workspace.dashboard(actor=owner)["version"], reason="Local handoff")
    assert workspace.dashboard(actor=owner)["reserved"] == 0
    second, _ = _queued(_work(setup), stamp=_stamp(1))
    rejected = _launch(owner, second)
    assert rejected.history.last().evidence["reason"] == "provider-capacity"
    assert _reconcile(owner, active).state == "accepted"


def test_invalid_terminal_provider_history_does_not_release_capacity(setup):
    owner = setup[0]
    queued, _ = _queued(_work(setup))
    active = _launch(owner, queued)
    # Deliberately inconsistent simulated ledger in disposable DB:
    # accepted cannot transition directly to succeeded.
    job = DispatchFixtureJob.objects.get(invocation_id=active.intent.invocation_id)
    DispatchFixtureReceipt.objects.create(job=job, sequence=2, state="succeeded", reason="provider-report")
    assert _reconcile(owner, active).state == "uncertain"
    second, _ = _queued(_work(setup), stamp=_stamp(1))
    rejected = _launch(owner, second)
    assert rejected.history.last().evidence["reason"] == "provider-capacity"


def test_issue_projection_integrity_before_admission(setup):
    owner = setup[0]
    queued, _ = _queued(_work(setup))
    claimed = _claim(owner, queued)
    Issue.objects.filter(pk=setup[3].pk).update(number=99)
    with pytest.raises(WorkflowConflict):
        executions.dispatch(actor=owner, execution_id=claimed.pk,
                            expected_version=claimed.version, fence=claimed.fence)
    assert not DispatchFixtureJob.objects.exists()


def test_automatic_mode_is_required_for_new_agentops_intents(setup):
    from apps.workflows.action_registry import specification, validate_inputs

    work = _work(setup)
    args, _ = work
    for mode in (None, "manual", "interactive", "unknown", True):
        with pytest.raises(ConfigurationError):
            dispatch.prepare(**args, action=AGENTOPS, frozen_utc=_stamp(),
                             destination="fixture-agentops-coordinated", execution_mode=mode)
    queued, queue_args = _queued(work)
    inputs = queue_args["inputs"]
    assert queued.intent.action_version == 2
    assert inputs["execution_mode"] == "automatic"
    legacy = {k: v for k, v in inputs.items() if k != "execution_mode"}
    assert validate_inputs(specification(AGENTOPS, 1), legacy) == legacy
    with pytest.raises(ConfigurationError):
        validate_inputs(specification(AGENTOPS), legacy)
    with pytest.raises(ConfigurationError):
        validate_inputs(specification(AGENTOPS), {**inputs, "execution_mode": "manual"})
