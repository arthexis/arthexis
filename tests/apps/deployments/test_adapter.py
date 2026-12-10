"""Fixture-only deployment, independent admission and post-effect acceptance."""

from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied

from apps.demand import services as demand, workspace
from apps.demand.models import Repository
from apps.deployments import adapter, services
from apps.deployments.models import DeploymentDecision, DeploymentPlan
from apps.governance.services import recover_owner_locally
from apps.workflows import definitions, dispatch_provider, executions
from apps.workflows import services as workflows
from apps.workflows.definitions import WorkflowConflict
from apps.workflows.models import DispatchFixtureJob, Execution
from tests.apps.deployments.test_plans import (
    CANARY, DESIRED, OLD, _freeze, _ingest, _inventory, _prepare, _probe, setup,
)

pytestmark = pytest.mark.django_db(transaction=True)
KEY = "fixture-service"


@pytest.fixture
def work(setup):
    owner, schema = setup
    args = _prepare(setup)
    plan, _ = _freeze(args)
    services.approve(actor=owner, plan_id=plan.pk, expected_digest=plan.digest)
    graph = {
        "schema_version": 1, "subject": {"definition": schema.definition.key, "revision": schema.number},
        "start": "canary", "steps": {
            "canary": {"kind": "wait", "edges": {"continue": {"target": "next"}}},
            "next": {"kind": "wait", "edges": {"continue": {"target": "done"}}},
            "done": {"kind": "terminal", "result": "success"},
        },
    }
    draft = definitions.create_definition(actor=owner, key="deploy-flow", graph=graph)
    draft = definitions.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    revision = definitions.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    item = plan.package.demand
    started = workflows.start(actor=owner, revision_id=revision.pk, subject_id=item.record_id,
                              expected_subject_version=item.record.version, command_id=uuid4())
    workspace.select_workflow(actor=owner, demand_id=item.pk, workflow_id=started.instance_id,
                              expected_version=workspace.dashboard(actor=owner)["version"])
    workspace.reserve(actor=owner, demand_id=item.pk,
                      expected_version=workspace.dashboard(actor=owner)["version"], command_id=uuid4())
    return owner, plan, started.instance_id, args


def _queue(work, action=adapter.DEPLOY, decision_id=0, plan=None):
    owner, original, instance, _ = work
    plan = plan or original
    inputs = adapter.prepare(actor=owner, instance_id=instance, action=action,
                             plan_id=plan.pk, decision_id=decision_id)
    preview = executions.preview(actor=owner, instance_id=instance, action=action, inputs=inputs)
    return executions.queue(actor=owner, instance_id=instance, action=action, inputs=inputs,
                            approval_digest=preview["approval_digest"], command_id=uuid4())


def _claim(owner, row):
    return executions.claim(actor=owner, execution_id=row.pk, expected_version=row.version)


def _dispatch(owner, row):
    row = _claim(owner, row)
    return executions.dispatch(actor=owner, execution_id=row.pk, expected_version=row.version, fence=row.fence)


def _finish(owner, row):
    dispatch_provider.advance_fixture(invocation_id=row.intent.invocation_id, expected_sequence=1, state="running")
    dispatch_provider.advance_fixture(invocation_id=row.intent.invocation_id, expected_sequence=2, state="succeeded")
    return executions.reconcile(actor=owner, execution_id=row.pk, expected_version=row.version)


def _decision(owner, row, kind):
    view = adapter.decision_preview(actor=owner, execution_id=row.pk, kind=kind)
    return adapter.decide(actor=owner, execution_id=row.pk, kind=kind, expected_digest=view["digest"])


def _advance(owner, instance):
    view = workflows.preview_transition(actor=owner, instance_id=instance, outcome="continue")
    workflows.transition(actor=owner, instance_id=instance, outcome="continue",
                         expected_version=view["version"], expected_subject_version=view["subject_version"],
                         approval_digest=view["approval_digest"], command_id=uuid4())


def test_exact_route_and_independent_acceptance_then_rollout(work):
    owner, plan, instance, args = work
    route = adapter.discover(actor=owner)
    assert not route["live_available"] and not route["ssh_fallback"]
    assert route["live_gates"] == [688, 689, 690]
    row = _queue(work)
    assert row.intent.inputs["revision"] == DESIRED
    assert row.intent.inputs["destination"] == CANARY
    assert row.intent.inputs["plan_digest"] == plan.digest
    running = _dispatch(owner, row)
    assert running.state == "accepted"
    done = _finish(owner, running)
    assert done.state == "succeeded" and not done.history.last().evidence["deployment_verified"]
    with pytest.raises(services.PlanConflict):
        _decision(owner, done, "accepted")
    _ingest(owner, "probe", _probe(KEY, activated=DESIRED, runtime="unknown"))
    with pytest.raises(services.PlanConflict):
        _decision(owner, done, "accepted")
    _ingest(owner, "probe", _probe(KEY, activated=DESIRED, runtime="healthy"))
    accepted = _decision(owner, done, "accepted")
    assert _decision(owner, done, "accepted").pk == accepted.pk
    _ingest(owner, "probe", _probe(KEY, target="fixture-secondary"))
    rollout = {**args, "phase": "rollout", "targets": ["fixture-secondary"]}
    assert "rollout-gated-by-canary-acceptance" in services.preview(**rollout)["document"]["blockers"]
    rollout["canary_acceptance"] = accepted.pk
    assert services.preview(**{**rollout, "extra_vars": {"profile": "minimal"}})["document"]["blockers"]
    next_plan, _ = _freeze(rollout)
    services.approve(actor=owner, plan_id=next_plan.pk, expected_digest=next_plan.digest)
    _advance(owner, instance)
    second = _dispatch(owner, _queue(work, plan=next_plan))
    assert second.state == "accepted" and second.intent.inputs["destination"] == "fixture-secondary"
    assert DispatchFixtureJob.objects.filter(admitted=True).count() == 2


def test_stale_or_offline_probe_blocks_rollout(work):
    owner, _, _, args = work
    row = _finish(owner, _dispatch(owner, _queue(work)))
    _ingest(owner, "probe", _probe(KEY, activated=DESIRED))
    accepted = _decision(owner, row, "accepted")
    offline = _probe(KEY, installation="unknown", runtime="unknown", activated=None, staged=None)
    offline["errors"] = ["inaccessible"]
    _ingest(owner, "probe", offline)
    _ingest(owner, "probe", _probe(KEY, target="fixture-secondary"))
    view = services.preview(**{**args, "phase": "rollout", "targets": ["fixture-secondary"],
                               "canary_acceptance": accepted.pk})
    assert "rollout-gated-by-canary-acceptance" in view["document"]["blockers"]
    with pytest.raises(services.PlanConflict):
        _decision(owner, row, "accepted")


def test_separate_rollback_approval_and_exact_previous_revision(work):
    owner, _, instance, _ = work
    row = _finish(owner, _dispatch(owner, _queue(work)))
    _ingest(owner, "probe", _probe(KEY, activated=DESIRED, runtime="unhealthy"))
    with pytest.raises(services.PlanConflict):
        _decision(owner, row, "accepted")
    _advance(owner, instance)
    with pytest.raises(services.PlanConflict):
        _queue(work, action=adapter.ROLLBACK)
    approved = _decision(owner, row, "rollback")
    assert approved.evidence["revision"] == OLD
    rollback = _queue(work, action=adapter.ROLLBACK, decision_id=approved.pk)
    assert rollback.intent.inputs["revision"] == OLD
    terminal = _finish(owner, _dispatch(owner, rollback))
    with pytest.raises(services.PlanConflict):
        _decision(owner, terminal, "accepted")
    _ingest(owner, "probe", _probe(KEY, activated=OLD, runtime="healthy"))
    assert _decision(owner, terminal, "accepted").evidence["revision"] == OLD
    assert DeploymentDecision.objects.count() == 2


def test_provider_scope_revocation_after_possible_delivery(work):
    owner, _, _, _ = work
    row = _claim(owner, _queue(work))
    admitted = executions._begin_dispatch(actor=owner, execution_id=row.pk,
                                          expected_version=row.version, fence=row.fence)
    _ingest(owner, "inventory", _inventory(KEY, ownership="foreign"))
    receipt = dispatch_provider.execute(admitted.intent, admitted.fence)
    assert receipt.reason == "provider-scope" and not receipt.job.admitted
    denied = executions.reconcile(actor=owner, execution_id=admitted.pk, expected_version=admitted.version)
    assert denied.state == "failed"
    assert not DispatchFixtureJob.objects.filter(admitted=True).exists()


def test_lost_receipt_and_no_replay(work, monkeypatch):
    owner, _, _, _ = work
    row = _claim(owner, _queue(work))
    admitted = executions._begin_dispatch(actor=owner, execution_id=row.pk,
                                          expected_version=row.version, fence=row.fence)
    uncertain = executions.reconcile(actor=owner, execution_id=admitted.pk, expected_version=admitted.version)
    assert uncertain.state == "uncertain"
    with pytest.raises(WorkflowConflict):
        executions.dispatch(actor=owner, execution_id=row.pk, expected_version=uncertain.version, fence=row.fence)
    assert not DispatchFixtureJob.objects.exists()
    dispatch_provider.execute(admitted.intent, admitted.fence)  # delayed first delivery only
    recovered = executions.reconcile(actor=owner, execution_id=row.pk, expected_version=uncertain.version)
    assert recovered.state == "accepted"
    with pytest.raises(ValueError):
        dispatch_provider.execute(admitted.intent, admitted.fence)
    with monkeypatch.context() as patch:
        patch.setattr(dispatch_provider, "observe", lambda _: None)
        unknown = executions.reconcile(actor=owner, execution_id=row.pk, expected_version=recovered.version)
    assert unknown.state == "uncertain"
    assert DispatchFixtureJob.objects.count() == 1


def test_revision_scope_owner_and_approval_revalidated(work, django_user_model):
    owner, plan, instance, _ = work
    row = _queue(work)
    with pytest.raises(services.PlanConflict):
        executions.preview(actor=owner, instance_id=instance, action=adapter.DEPLOY,
                           inputs={**row.intent.inputs, "revision": OLD})
    claimed = _claim(owner, row)
    repo = Repository.objects.get(external_id=11)
    demand.disable_repository(actor=owner, external_id=11, expected_version=repo.version)
    with pytest.raises(services.PlanConflict):
        executions.dispatch(actor=owner, execution_id=claimed.pk, expected_version=claimed.version, fence=claimed.fence)
    other = django_user_model.objects.create_superuser(username="replacement")
    recover_owner_locally(owner_id=other.pk, expected_epoch=1)
    with pytest.raises(PermissionDenied):
        adapter.discover(actor=owner)
    with pytest.raises(services.PlanConflict):
        adapter.prepare(actor=other, instance_id=instance, action=adapter.DEPLOY, plan_id=plan.pk)
    assert not DispatchFixtureJob.objects.exists()
    assert Execution.objects.get(pk=row.pk).state == "claimed"
    assert DeploymentPlan.objects.count() == 1


def test_later_possible_delivery_invalidates_canary_acceptance(work):
    owner, _, instance, args = work
    row = _finish(owner, _dispatch(owner, _queue(work)))
    _ingest(owner, "probe", _probe(KEY, activated=DESIRED))
    accepted = _decision(owner, row, "accepted")
    rollback = _decision(owner, row, "rollback")
    _advance(owner, instance)
    claimed = _claim(owner, _queue(work, action=adapter.ROLLBACK, decision_id=rollback.pk))
    executions._begin_dispatch(actor=owner, execution_id=claimed.pk,
                               expected_version=claimed.version, fence=claimed.fence)
    _ingest(owner, "probe", _probe(KEY, target="fixture-secondary"))
    view = services.preview(**{**args, "phase": "rollout", "targets": ["fixture-secondary"],
                               "canary_acceptance": accepted.pk})
    assert "rollout-gated-by-canary-acceptance" in view["document"]["blockers"]
