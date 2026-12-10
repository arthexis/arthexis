"""Owner-scoped fixture plans, exact evidence and no host effects."""

from copy import deepcopy
from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration import services as config
from apps.configuration.codec import ConfigurationError, canonical_json
from apps.demand import changes, services as demand
from apps.demand.change_fixtures import FixturePull
from apps.demand.models import Repository
from apps.deployments import services
from apps.deployments.fixtures import FixtureDocument
from apps.deployments.models import DeploymentPlan, FixtureObservation, PlanApproval
from apps.events.models import EventEnvelope
from apps.governance.services import bootstrap_owner, recover_owner_locally
from tests.apps.demand.test_changes import payload

pytestmark = pytest.mark.django_db
DESIRED = "c" * 40
OLD = "d" * 40
CANARY = "fixture-canary"


@pytest.fixture
def setup(django_user_model):
    owner = django_user_model.objects.create_superuser(username="deploy-owner")
    bootstrap_owner(actor=owner)
    draft = config.create_definition(actor=owner, key="deployment-work",
        document={"schema_version": 1, "kind": "record", "fields": []})
    draft = config.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    revision = config.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    return owner, revision


def _package(setup, repo=11):
    owner, revision = setup
    demand.register_repository(actor=owner, external_id=repo, name=f"fixture/repo-{repo}")

    def record():
        return config.create_record(actor=owner, revision_id=revision.pk, values={}, relations={})

    item = demand.create_demand(actor=owner, record_id=record().pk, kind="request")
    package = changes.create_package(actor=owner, demand_id=item.pk, record_id=record().pk)
    line = changes.add_line(actor=owner, package_id=package.pk, expected_version=1, record_id=record().pk)
    pull = changes.observe_pull(actor=owner, source=FixturePull(
        uuid4(), canonical_json(payload(repo=repo)),
    )).pull
    changes.link_pull(actor=owner, package_id=package.pk, expected_version=2, line_id=line.pk, pull_id=pull.pk)
    view = changes.preview(actor=owner, package_id=package.pk)
    review = changes.review(actor=owner, package_id=package.pk, expected_version=view["version"],
                            approval_digest=view["approval_digest"])
    changes.accept(actor=owner, package_id=package.pk, expected_version=review.sequence)
    return package, pull


def _stamp(seconds=0):
    return (timezone.now() - timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")


def _inventory(key, *, stamp=None, ownership="local", component="managed"):
    return {"catalog": key, "observed_at": stamp or _stamp(), "targets": [
        {"id": CANARY, "identity": "identity:" + CANARY,
         "ownership": ownership, "component": component},
        {"id": "fixture-secondary", "identity": "identity:fixture-secondary",
         "ownership": "local", "component": "managed"},
        {"id": "fixture-prohibited", "identity": "identity:fixture-prohibited",
         "ownership": "prohibited", "component": "unknown"},
    ]}


def _probe(key, *, stamp=None, target=CANARY, installation="activated", runtime="healthy",
           activated=OLD, staged=DESIRED):
    evidence = ["source"]
    if staged is not None:
        evidence.append("staging")
    if activated is not None:
        evidence.append("activation")
    if runtime != "unknown":
        evidence.append("runtime")
    if installation == "unavailable":
        evidence.append("absence")
    return {"catalog": key, "target": target, "identity": "identity:" + target,
            "observed_at": stamp or _stamp(), "source_revision": DESIRED,
            "staged_revision": staged, "activated_revision": activated,
            "installation_state": installation, "runtime_state": runtime,
            "evidence": evidence, "errors": []}


def _ingest(owner, kind, data, key=None):
    return services.ingest(actor=owner, source=FixtureDocument(key or uuid4(), kind, canonical_json(data)))


def _prepare(setup, key="fixture-service", repo=11):
    owner, _ = setup
    package, pull = _package(setup, repo)
    _ingest(owner, "inventory", _inventory(key))
    _ingest(owner, "probe", _probe(key))
    return {"actor": owner, "package_id": package.pk, "pull_id": pull.pk,
            "catalog_id": key, "targets": [CANARY], "phase": "canary",
            "operation": "update", "revision": DESIRED, "extra_vars": {"profile": "standard"}}


def _freeze(args):
    view = services.preview(**args)
    assert not view["document"]["blockers"], view
    plan = services.freeze(**args, command_id=uuid4(), expected_digest=view["digest"])
    return plan, view


def test_exact_plan_approval_and_redacted_preview(setup):
    args = _prepare(setup)
    owner = args["actor"]
    view = services.preview(**args)
    assert view["preview_kind"] == "fixture-static" and not view["apply_available"]
    assert "standard" not in canonical_json(view)
    state = view["document"]["targets"][0]
    assert state["current"]["staged_revision"] == DESIRED
    assert state["current"]["activated_revision"] == OLD
    assert not state["desired_activated"] and state["runtime_healthy"]
    assert view["document"]["catalog"]["playbook"] == "fixture/service.yml"
    changed = services.preview(**{**args, "extra_vars": {"profile": "minimal"}})
    assert changed["digest"] != view["digest"]
    with pytest.raises(services.PlanConflict):
        services.freeze(**{**args, "extra_vars": {"profile": "minimal"}},
                        command_id=uuid4(), expected_digest=view["digest"])
    key = uuid4()
    plan = services.freeze(**args, command_id=key, expected_digest=view["digest"])
    assert services.freeze(**args, command_id=key, expected_digest=view["digest"]).pk == plan.pk
    assert not services.inspect(actor=owner, plan_id=plan.pk)["approved"]
    approval = services.approve(actor=owner, plan_id=plan.pk, expected_digest=plan.digest)
    assert services.approve(actor=owner, plan_id=plan.pk, expected_digest=plan.digest).pk == approval.pk
    result = services.inspect(actor=owner, plan_id=plan.pk)
    assert result["approval_current"] and not result["apply_available"]
    assert "standard" not in canonical_json(result)
    assert EventEnvelope.objects.filter(event_type="deployment.plan.approved").count() == 1
    with pytest.raises(ConfigurationError):
        DeploymentPlan.objects.filter(pk=plan.pk).update(digest="0" * 64)


def test_target_scope_rollout_and_unsupported_check_mode(setup):
    args = _prepare(setup)
    owner = args["actor"]
    for targets in (["fixture-secondary"], [CANARY, "fixture-secondary"], ["fixture-prohibited"]):
        with pytest.raises(services.PlanConflict):
            services.preview(**{**args, "targets": targets})
    for targets in (["all"], [CANARY, CANARY], ["gway-001"]):
        with pytest.raises(ConfigurationError):
            services.preview(**{**args, "targets": targets})
    rollout = services.preview(**{**args, "phase": "rollout", "targets": ["fixture-prohibited"]})
    assert "rollout-gated-by-canary-acceptance" in rollout["document"]["blockers"]
    assert "fixture-prohibited:ownership-or-scope" in rollout["document"]["blockers"]
    _ingest(owner, "inventory", _inventory("fixture-unsupported"))
    _ingest(owner, "probe", _probe("fixture-unsupported"))
    unsupported = services.preview(**{**args, "catalog_id": "fixture-unsupported"})
    assert "check-mode-unsupported" in unsupported["document"]["blockers"]
    with pytest.raises(services.PlanConflict):
        services.freeze(**{**args, "catalog_id": "fixture-unsupported"},
                        command_id=uuid4(), expected_digest=unsupported["digest"])


def test_singleton_install_requires_verified_absence(setup):
    args = _prepare(setup, key="fixture-remote", repo=12)
    owner = args["actor"]
    assert not services.preview(**args)["document"]["blockers"]
    install = {**args, "operation": "install"}
    assert services.preview(**install)["document"]["blockers"]
    _ingest(owner, "inventory", _inventory("fixture-remote", ownership="foreign", component="managed"))
    assert services.preview(**args)["document"]["blockers"]
    _ingest(owner, "inventory", _inventory("fixture-remote", component="absent"))
    _ingest(owner, "probe", _probe("fixture-remote", installation="unavailable", runtime="unknown",
                                  activated=None, staged=None))
    assert not services.preview(**install)["document"]["blockers"]
    assert services.preview(**args)["document"]["blockers"]


def test_observed_state_never_infers_activation_or_runtime(setup):
    owner, _ = setup
    key = "fixture-service"
    unknown = services.observe_state(actor=owner, catalog_id=key, target=CANARY, desired_revision=DESIRED)
    assert unknown["current"]["installation_state"] == "unknown"
    _ingest(owner, "probe", _probe(key, installation="staged", runtime="unknown", activated=None))
    staged = services.observe_state(actor=owner, catalog_id=key, target=CANARY, desired_revision=DESIRED)
    assert not staged["desired_activated"] and not staged["runtime_healthy"]
    _ingest(owner, "probe", _probe(key, activated=DESIRED, runtime="unknown"))
    active = services.observe_state(actor=owner, catalog_id=key, target=CANARY, desired_revision=DESIRED)
    assert active["desired_activated"] and not active["runtime_healthy"]
    _ingest(owner, "probe", _probe(key, activated=None, staged=None, installation="unknown"))
    healthy = services.observe_state(actor=owner, catalog_id=key, target=CANARY, desired_revision=DESIRED)
    assert healthy["runtime_healthy"] and not healthy["desired_activated"]


def test_replay_older_conflict_and_stale_evidence(setup, monkeypatch):
    args = _prepare(setup)
    owner = args["actor"]
    plan, _ = _freeze(args)
    services.approve(actor=owner, plan_id=plan.pk, expected_digest=plan.digest)
    current = FixtureObservation.objects.filter(kind="probe").first()
    assert _ingest(owner, "probe", current.payload, current.delivery_id).pk == current.pk
    _ingest(owner, "probe", _probe("fixture-service", stamp=_stamp(30)))
    assert services.inspect(actor=owner, plan_id=plan.pk)["approval_current"]
    changed = deepcopy(current.payload)
    changed["runtime_state"] = "unhealthy"
    with pytest.raises(services.PlanConflict):
        _ingest(owner, "probe", changed, current.delivery_id)
    _ingest(owner, "probe", changed)
    assert not services.inspect(actor=owner, plan_id=plan.pk)["approval_current"]
    state = services.observe_state(actor=owner, catalog_id="fixture-service", target=CANARY, desired_revision=DESIRED)
    assert state["observation"]["status"] == "conflict"
    assert state["current"]["runtime_state"] == "unknown"
    _ingest(owner, "probe", _probe("fixture-service"))
    now = timezone.now()
    monkeypatch.setattr(timezone, "now", lambda: now + timedelta(minutes=16))
    state = services.observe_state(actor=owner, catalog_id="fixture-service", target=CANARY, desired_revision=DESIRED)
    assert state["observation"]["status"] == "stale"
    assert state["historical"]["runtime_state"] == "healthy" and not state["runtime_healthy"]


def test_scope_recovery_and_atomic_approval(setup, django_user_model, monkeypatch):
    args = _prepare(setup)
    owner = args["actor"]
    plan, _ = _freeze(args)

    def fail(**kwargs):
        raise RuntimeError("outbox unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(services, "publish", fail)
        with pytest.raises(RuntimeError):
            services.approve(actor=owner, plan_id=plan.pk, expected_digest=plan.digest)
    assert not PlanApproval.objects.exists()
    services.approve(actor=owner, plan_id=plan.pk, expected_digest=plan.digest)
    repo = Repository.objects.get(external_id=11)
    demand.disable_repository(actor=owner, external_id=11, expected_version=repo.version)
    assert not services.inspect(actor=owner, plan_id=plan.pk)["approval_current"]
    second = django_user_model.objects.create_superuser(username="replacement")
    recover_owner_locally(owner_id=second.pk, expected_epoch=1)
    with pytest.raises(PermissionDenied):
        services.inspect(actor=owner, plan_id=plan.pk)
    assert not services.inspect(actor=second, plan_id=plan.pk)["approval_current"]
    assert PlanApproval.objects.count() == 1


def test_strict_fixture_schema_and_revision_binding(setup):
    args = _prepare(setup)
    owner = args["actor"]
    view = services.preview(**{**args, "revision": OLD})
    assert "revision-not-accepted-catalog-pull" in view["document"]["blockers"]
    for values in ({"profile": "standard", "password": "secret"}, {"profile": "arbitrary"}):
        with pytest.raises(ConfigurationError):
            services.preview(**{**args, "extra_vars": values})
    bad = _probe("fixture-service")
    bad["evidence"].remove("activation")
    with pytest.raises(ConfigurationError):
        _ingest(owner, "probe", bad)
    bad = _inventory("fixture-service")
    bad["targets"][2]["ownership"] = "local"
    with pytest.raises(ConfigurationError):
        _ingest(owner, "inventory", bad)
    assert FixtureObservation.objects.count() == 2


def test_catalog_change_invalidates_prior_inventory_and_probe(setup, monkeypatch):
    from apps.deployments import fixtures

    args = _prepare(setup)
    owner = args["actor"]
    plan, _ = _freeze(args)
    services.approve(actor=owner, plan_id=plan.pk, expected_digest=plan.digest)
    monkeypatch.setitem(fixtures._CATALOG, "fixture-service", (11, "fixture/revised.yml", True, False))
    view = services.preview(**args)["document"]
    assert "inventory-catalog-changed" in view["blockers"]
    assert view["targets"][0]["ownership"] == "unknown"
    assert view["targets"][0]["current"]["runtime_state"] == "unknown"
    assert not services.inspect(actor=owner, plan_id=plan.pk)["approval_current"]
