from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied

from apps.configuration.codec import ConfigurationError
from apps.demand import drive_operations, drives, release_trains
from apps.demand.models import Repository, StrategicRevision
from apps.governance.services import GovernanceConflict, recover_owner_locally
from tests.apps.demand.test_drives import context, prepare_args, setup

pytestmark = pytest.mark.django_db


def train_for(ctx, name="arthexis/train-provider"):
    repo = Repository.objects.create(provider="github-inventory-v1", external_id=9001,
        name=name, status="inventory-only", enabled=False)
    doc = {"schema": 1, "key": "coordinated", "issue": {"repository": repo.name, "number": 9},
           "transition": "Verify activation.", "components": [{"key": "provider",
           "repository": repo.name, "repository_id": repo.external_id, "pull_id": 9002,
           "number": 3, "head": "a"*40, "base": "b"*40, "depends_on": []}]}
    return release_trains.declare(actor=ctx["actor"], command_id=uuid4(), document=doc)


def bind_args(ctx, train):
    story = StrategicRevision.objects.get(pk=ctx["story_revision_id"])
    return {"story_revision_id": story.pk, "link_set_id": story.link_sets.latest("number").pk,
            "train_key": train.key, "expected_manifest_digest": train.digest, "command_id": str(uuid4())}


def binding(ctx, args):
    return drive_operations.call(actor=ctx["actor"], operation="arthexis_drive_release_train_bind", arguments=args)


def locator(handoff):
    return {k: handoff["handoff"][k] for k in ("drive_id", "attempt_id")} | {
        "handoff_digest": handoff["handoff_digest"]}


def advisory(ctx, handoff):
    return drive_operations.call(actor=ctx["actor"], operation="arthexis_drive_release_train_context",
                                 arguments=locator(handoff))


def test_binding_fences_old_handoff_and_preserves_v1(setup):
    ctx, _ = context(setup, "release-drive")
    previous = prepare_args(ctx)
    train = train_for(ctx)
    args = bind_args(ctx, train)
    result = binding(ctx, args)
    assert binding(ctx, args) == result
    with pytest.raises(GovernanceConflict):
        drives.prepare(**previous)
    handoff = drives.prepare(**prepare_args(ctx))
    assert handoff["handoff"]["schema_version"] == 1
    assert "train_key" not in handoff["handoff"]
    assert advisory(ctx, handoff)["manifest_digest"] == train.digest
    assert advisory(ctx, handoff)["next_action"] == "refresh_or_review_evidence"
    assert advisory(ctx, handoff)["execution_authorized"] is False
    with pytest.raises(ConfigurationError):
        drive_operations.call(actor=ctx["actor"], operation="arthexis_drive_release_train_context",
                             arguments={**locator(handoff), "train_key": "other"})


def test_binding_owner_and_scope(setup, django_user_model):
    ctx, _ = context(setup, "release-epoch")
    train = train_for(ctx)
    args = bind_args(ctx, train)
    other = django_user_model.objects.create_superuser(username="unrelated-train-owner")
    with pytest.raises(PermissionDenied):
        binding({**ctx, "actor": other}, args)
    with pytest.raises(GovernanceConflict):
        binding(ctx, {**args, "link_set_id": args["link_set_id"]+1})
    binding(ctx, args)
    handoff = drives.prepare(**prepare_args(ctx))
    recover_owner_locally(owner_id=other.pk, expected_epoch=1)
    with pytest.raises(GovernanceConflict):
        advisory({**ctx, "actor": other}, handoff)


def test_advisory_rechecks_historical_ci_and_moved_head(setup):
    from tests.apps.demand.test_release_trains import capture, checks

    ctx, _ = context(setup, "release-observe")
    train = train_for(ctx)
    binding(ctx, bind_args(ctx, train))
    handoff = drives.prepare(**prepare_args(ctx))
    row = train.manifest["components"][0]
    capture(ctx["actor"], row)
    ci = checks(train.manifest)
    receipt = release_trains.inspect(actor=ctx["actor"], key=train.key, checks=ci)
    current = advisory(ctx, handoff)
    assert current["inspection_id"] == receipt.pk
    assert current["inspection_digest"] == receipt.digest
    assert current["components"][0]["head"] == row["head"]
    assert current["next_action"] == "verify_native_admission_and_transition"
    plan = drive_operations.call(actor=ctx["actor"], operation="arthexis_drive_inspect",
                                 arguments={"drive_id": handoff["drive_id"]})["continuation"]
    assert plan["action"] == "verify_native_merge_admission"
    assert plan["expected_head"] == row["head"] and plan["expected_base"] == row["base"]
    assert plan["manifest_digest"] == train.digest
    assert plan["inspection_digest"] == receipt.digest
    assert not plan["execution_authorized"]
    capture(ctx["actor"], row, head="c"*40)
    moved = advisory(ctx, handoff)
    assert moved["inspection_id"] == receipt.pk
    assert moved["components"][0]["source"] == "revision_changed"
    assert moved["next_action"] == "review_new_manifest"
    assert moved["execution_authorized"] is False
    new_plan = drive_operations.call(actor=ctx["actor"], operation="arthexis_drive_inspect",
                                     arguments={"drive_id": handoff["drive_id"]})["continuation"]
    assert new_plan["action"] == "review_new_manifest"
    assert new_plan["digest"] != plan["digest"]


def op(ctx, name, args):
    return drive_operations.call(actor=ctx["actor"], operation="arthexis_drive_release_train_"+name,
                                 arguments=args)


def test_checkpoint_scopes_exact_inspection_and_replays(setup):
    from tests.apps.demand.test_drives import checkpoint
    from apps.demand.models import DriveCheckpoint, ReleaseTrainCheckpointEvidence

    ctx, started = context(setup, "release-checkpoint")
    train = train_for(ctx)
    binding(ctx, bind_args(ctx, train))
    handoff = drives.prepare(**prepare_args(ctx))
    inspection = release_trains.inspect(actor=ctx["actor"], key=train.key)
    report = checkpoint(ctx, handoff, started.pk)["report"]
    args = {"attempt_id": locator(handoff)["attempt_id"], "report": report,
            "inspection_id": inspection.pk, "inspection_digest": inspection.digest}
    with pytest.raises(ConfigurationError):
        op(ctx, "checkpoint", {**args, "inspection_digest": "a"*64})
    assert DriveCheckpoint.objects.count() == 0
    saved = op(ctx, "checkpoint", args)
    assert op(ctx, "checkpoint", args) == saved
    assert saved["checkpoint"]["report"] == report
    assert saved["checkpoint"]["verification"] == "unverified"
    assert op(ctx, "checkpoint_reference", locator(handoff))["evidence_id"] == saved["evidence_id"]
    assert ReleaseTrainCheckpointEvidence.objects.count() == 1


def test_native_merge_and_deployment_reconcile_without_retry(setup):
    from django.utils import timezone
    from apps.demand import github_work, repository_deployment
    from tests.apps.demand.test_release_trains import capture, checks

    ctx, _ = context(setup, "release-effects")
    train = train_for(ctx, name="arthexis/arthexis")
    binding(ctx, bind_args(ctx, train))
    handoff = drives.prepare(**prepare_args(ctx))
    loc = locator(handoff)
    row = train.manifest["components"][0]
    capture(ctx["actor"], row)
    release_trains.inspect(actor=ctx["actor"], key=train.key, checks=checks(train.manifest))
    args = {**loc, "component": "provider", "phase": "merge", "target": "",
            "request_id": "", "revision": row["head"], "command_id": str(uuid4())}
    tracked = op(ctx, "track_effect", args)
    assert tracked["status"] == "reconcile_required"
    assert op(ctx, "track_effect", args) == tracked
    assert advisory(ctx, handoff)["next_action"] == "reconcile_existing_effects"
    plan = drive_operations.call(actor=ctx["actor"], operation="arthexis_drive_inspect",
                                 arguments={"drive_id": handoff["drive_id"]})["continuation"]
    assert plan["action"] == "reconcile_existing_effect"
    assert not plan["execution_authorized"]
    refresh = op(ctx, "refresh", loc)["tickets"][0]
    stamp = timezone.now().isoformat()
    github_work.reconcile(actor=ctx["actor"], repository_id=row["repository_id"], document={
        "id": row["repository_id"], "name": row["repository"], "captured_at": stamp,
        "issues": [], "refresh_id": refresh["refresh_id"], "pulls": [{"id": row["pull_id"],
        "number": row["number"], "state": "merged", "head": row["head"],
        "base": "c"*40, "updated_at": stamp, "merge_commit": "d"*40}]})
    merged = op(ctx, "reconcile", loc)["effects"][0]
    assert merged["status"] == "merge_observed" and merged["observed_merge_commit"] == "d"*40
    dep = {**args, "phase": "deployment", "target": "gway-001", "request_id": "e"*32,
           "revision": "d"*40, "command_id": str(uuid4())}
    assert op(ctx, "track_effect", dep)["status"] == "reconcile_required"
    with pytest.raises(GovernanceConflict):
        op(ctx, "track_effect", {**dep, "request_id": "f"*32, "command_id": str(uuid4())})
    repository_deployment.ingest(actor=ctx["actor"], rows=[{
        "application": "arthexis", "external_id": row["repository_id"], "target": dep["target"],
        "request_id": dep["request_id"], "revision": dep["revision"], "state": "succeeded", "exit_code": 0,
        "finished_at": timezone.now().isoformat(), "declaration_sha256": "a"*64}])
    result = op(ctx, "reconcile", loc)["effects"][1]
    assert result["status"] == "terminal_success" and result["receipt_id"]
    assert not result["activation_verified"] and not result["retry_authorized"]
    assert advisory(ctx, handoff)["components"][0]["next_step"] == "verify_runtime_activation"
    from apps.demand import workbench_queue
    from apps.demand.models import ReleaseTrainEffect, ReleaseTrainInspection
    before = (ReleaseTrainEffect.objects.count(), ReleaseTrainInspection.objects.count())
    delivery = workbench_queue.overview(actor=ctx["actor"])["delivery"]
    assert delivery[0]["reason"] == "Verify runtime activation"
    assert not delivery[0]["activation_verified"]
    assert (ReleaseTrainEffect.objects.count(), ReleaseTrainInspection.objects.count()) == before



def test_historical_checkpoint_reconciles_late_receipt_without_reopening(setup, monkeypatch, django_user_model):
    from django.utils import timezone
    from apps.demand import github_work, repository_deployment
    from apps.demand.models import DriveAttempt, DriveCheckpoint, ReleaseTrainEffect
    from tests.apps.demand.test_drives import checkpoint
    from tests.apps.demand.test_release_trains import capture, checks

    ctx, started = context(setup, "release-historical")
    owner = ctx["actor"]
    train = train_for(ctx, name="arthexis/arthexis")
    binding(ctx, bind_args(ctx, train))
    handoff = drives.prepare(**prepare_args(ctx))
    loc = locator(handoff)
    row = train.manifest["components"][0]
    capture(owner, row)
    refresh = op(ctx, "refresh", loc)["tickets"][0]
    stamp = timezone.now().isoformat()
    github_work.reconcile(actor=owner, repository_id=row["repository_id"], document={
        "id": row["repository_id"], "name": row["repository"], "captured_at": stamp,
        "issues": [], "refresh_id": refresh["refresh_id"], "pulls": [{"id": row["pull_id"],
        "number": row["number"], "state": "merged", "head": row["head"],
        "base": "c"*40, "updated_at": stamp, "merge_commit": "d"*40}]})
    inspection = release_trains.inspect(actor=owner, key=train.key, checks=checks(train.manifest))
    dep = {**loc, "component": "provider", "phase": "deployment", "target": "gway-001",
           "request_id": "e"*32, "revision": "d"*40, "command_id": str(uuid4())}
    pending = op(ctx, "track_effect", dep)
    assert pending["status"] == "reconcile_required"
    report = checkpoint(ctx, handoff, started.pk)["report"]
    saved = op(ctx, "checkpoint", {"attempt_id": loc["attempt_id"], "report": report,
        "inspection_id": inspection.pk, "inspection_digest": inspection.digest})

    # The original handoff is resolved and expired, and its current source pins
    # are unavailable. This must fence every action except historical reads.
    monkeypatch.setattr(drives, "_now", lambda: handoff["handoff"]["expires_at"] + 1)

    def changed_context(*args, **kwargs):
        raise ConfigurationError("Fresh open issue source required.")

    monkeypatch.setattr(drives, "_context", changed_context)
    assert op(ctx, "reconcile", loc)["effects"] == [pending]
    repository_deployment.ingest(actor=owner, rows=[{
        "application": "arthexis", "external_id": row["repository_id"], "target": dep["target"],
        "request_id": dep["request_id"], "revision": dep["revision"], "state": "succeeded", "exit_code": 0,
        "finished_at": timezone.now().isoformat(), "declaration_sha256": "a"*64}])
    result = op(ctx, "reconcile", loc)
    observed = result["effects"][0]
    assert observed["effect_id"] == pending["effect_id"]
    assert observed["effect_digest"] == pending["effect_digest"]
    assert observed["status"] == "terminal_success" and observed["receipt_id"]
    assert not observed["retry_authorized"] and not result["execution_authorized"]
    assert not observed["activation_verified"]
    assert op(ctx, "reconcile", loc) == result
    assert op(ctx, "checkpoint_reference", loc)["evidence_id"] == saved["evidence_id"]
    for operation in ("context", "refresh"):
        with pytest.raises(GovernanceConflict):
            op(ctx, operation, loc)
    with pytest.raises(GovernanceConflict):
        op(ctx, "track_effect", dep)
    with pytest.raises(ConfigurationError):
        op(ctx, "reconcile", {**loc, "handoff_digest": "0"*64})
    assert DriveAttempt.objects.count() == DriveCheckpoint.objects.count() == ReleaseTrainEffect.objects.count() == 1
    assert DriveCheckpoint.objects.get().digest == saved["checkpoint"]["digest"]
    other = django_user_model.objects.create_superuser(username="historical-new-owner")
    recover_owner_locally(owner_id=other.pk, expected_epoch=1)
    with pytest.raises(ConfigurationError):
        op({**ctx, "actor": other}, "reconcile", loc)


def test_collector_distinguishes_native_merge_from_synthetic_sha():
    from pathlib import Path
    import runpy

    project = Path(__file__).resolve().parents[3]
    pull = runpy.run_path(str(project / "scripts/github-work.py"))["_pull"]
    source = {"id": 1, "number": 2, "state": "open", "head": {"sha": "a"*40},
              "base": {"repo": {"id": 3}, "sha": "b"*40}, "updated_at": "2026-01-01T00:00:00Z",
              "merge_commit_sha": "c"*40}
    assert "merge_commit" not in pull(source, {"id": 3})
    merged = {**source, "state": "closed", "merged_at": source["updated_at"]}
    assert pull(merged, {"id": 3})["merge_commit"] == "c"*40
    with pytest.raises(ValueError):
        pull({**merged, "merge_commit_sha": None}, {"id": 3})


def test_runtime_target_scope_rollback_and_unknown(setup):
    from datetime import timedelta
    from django.utils import timezone
    from apps.demand import github_work, repository_runtime
    from tests.apps.demand.test_release_trains import capture, checks

    ctx, _ = context(setup, "release-runtime")
    owner = ctx["actor"]
    old = train_for(ctx, name="arthexis/arthexis")
    provider = {**old.manifest["components"][0], "activation_targets": ["ocpp-abb-1"]}
    client_repo = Repository.objects.create(provider="github-inventory-v1", external_id=9003,
        name="arthexis/client", status="inventory-only", enabled=False)
    client = {"key": "client", "repository": client_repo.name, "repository_id": 9003,
              "pull_id": 9004, "number": 4, "head": "e"*40, "base": "f"*40,
              "depends_on": [{"key": "provider", "requires": "activation"}], "activation_targets": []}
    doc = {**old.manifest, "schema": 2, "key": "runtime", "components": [provider, client]}
    train = release_trains.declare(actor=owner, command_id=uuid4(), document=doc)
    binding(ctx, bind_args(ctx, train))
    handoff = drives.prepare(**prepare_args(ctx))
    capture(owner, provider)
    capture(owner, client)
    refresh_id = github_work.request_refresh(actor=owner, repository_id=Repository.objects.get(
        external_id=provider["repository_id"]).pk, key="test-runtime", pulls=[provider["pull_id"]])
    stamp = timezone.now().isoformat()
    github_work.reconcile(actor=owner, repository_id=provider["repository_id"], document={
        "id": provider["repository_id"], "name": provider["repository"], "captured_at": stamp,
        "issues": [], "refresh_id": refresh_id, "pulls": [{"id": provider["pull_id"], "number": provider["number"],
        "state": "merged", "head": provider["head"], "base": provider["base"],
        "updated_at": stamp, "merge_commit": "d"*40}]})
    release_trains.inspect(actor=owner, key=train.key, checks=checks(train.manifest))
    assert advisory(ctx, handoff)["components"][1]["next_step"] == "verify_dependencies"
    row = {"repository": provider["repository"], "target": "ocpp-abb-1", "revision": "d"*40,
           "probe": "arthexis_pinned_process", "runtime_state": "healthy", "observed_at": timezone.now().isoformat()}
    assert repository_runtime.ingest(actor=owner, rows=[row]) == {"created": 1}
    assert repository_runtime.ingest(actor=owner, rows=[row]) == {"created": 0}
    result = advisory(ctx, handoff)
    assert result["components"][0]["activation_verified"]
    assert result["components"][1]["next_step"] == "verify_native_merge_admission"
    assert result["execution_authorized"] is False
    with pytest.raises(ConfigurationError):
        repository_runtime.ingest(actor=owner, rows=[{**row, "target": "gway-001"}])
    with pytest.raises(ConfigurationError):
        repository_runtime.ingest(actor=owner, rows=[{**row,
            "observed_at": (timezone.now() - timedelta(minutes=6)).isoformat()}])
    repository_runtime.ingest(actor=owner, rows=[{**row, "revision": "c"*40,
                                                "observed_at": timezone.now().isoformat()}])
    assert advisory(ctx, handoff)["components"][1]["next_step"] == "verify_dependencies"
    repository_runtime.ingest(actor=owner, rows=[{**row, "revision": None, "runtime_state": "unknown",
                                                "observed_at": timezone.now().isoformat()}])
    assert not advisory(ctx, handoff)["components"][0]["activation_verified"]


def test_prepare_native_merge_exact_intent_no_replay(setup):
    from tests.apps.demand.test_release_trains import capture, checks

    ctx, started = context(setup, "release-prepare-native")
    train = train_for(ctx)
    binding(ctx, bind_args(ctx, train))
    handoff = drives.prepare(**prepare_args(ctx))
    row = train.manifest["components"][0]
    args = {**locator(handoff), "component": "provider", "command_id": str(uuid4())}
    with pytest.raises(GovernanceConflict):
        op(ctx, "prepare_merge", args)
    capture(ctx["actor"], row)
    release_trains.inspect(actor=ctx["actor"], key=train.key, checks=checks(train.manifest))
    ready = op(ctx, "prepare_merge", args)
    assert ready["native_request"] == {
        "repository_full_name": row["repository"], "pr_number": row["number"],
        "expected_head_sha": row["head"], "expected_base_sha": row["base"]}
    assert ready["execution_authorized"] is False
    assert ready["effect"]["status"] == "reconcile_required"
    assert op(ctx, "prepare_merge", args)["native_request"] is None
    with pytest.raises(GovernanceConflict):
        op(ctx, "prepare_merge", {**args, "command_id": str(uuid4())})
    from tests.apps.demand.test_drives import checkpoint
    drives.record_checkpoint(**checkpoint(ctx, handoff, started.pk))
    resumed = drives.prepare(**prepare_args(ctx))
    assert op(ctx, "reconcile", locator(resumed))["effects"][0]["effect_id"] == ready["effect"]["effect_id"]
    assert advisory(ctx, resumed)["next_action"] == "reconcile_existing_effects"
    assert op(ctx, "prepare_merge", {**args, **locator(resumed)})["native_request"] is None


def test_watchtower_requires_both_native_processes_and_bridge(monkeypatch):
    from pathlib import Path
    import runpy
    import subprocess

    project = Path(__file__).resolve().parents[3]
    collector = runpy.run_path(str(project / "scripts/sync-repository-catalog.py"))
    release = Path("/opt/gway-mcp/releases") / ("d"*40)
    units = {"gway-mcp-gateway.service": 21, "gway-mcp-link.service": 22,
             "gway-mcp-private-bridge.service": 23}
    processes = {"21": f"/usr/bin/python3 -I {release}/run.py mcp_bearer_gateway --port 19010",
                 "22": f"/usr/bin/python3 -I {release}/run.py mcp_link_http --port 19012"}
    def run(args, **kwargs):
        assert args[:3] == ["systemctl", "is-active", "--quiet"]
        assert args[3] in units
    def output(args, **kwargs):
        if args[0] == "systemctl":
            return str(units[args[2]])
        return processes[args[2]]
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(subprocess, "check_output", output)
    assert collector["watchtower_processes"](release) == (21, 22, 23)
    processes["22"] = processes["22"].replace("d"*40, "e"*40)
    with pytest.raises(ValueError):
        collector["watchtower_processes"](release)
    row = collector["runtime_observation"]("arthexis/gway-remote", "watchtower",
        "watchtower_pinned_processes", lambda: collector["watchtower_processes"](release), "healthy")
    assert row["revision"] is None and row["runtime_state"] == "unknown"


def test_watchtower_and_node_activation_are_independent(setup):
    from django.utils import timezone
    from apps.demand import repository_runtime

    ctx, _ = context(setup, "runtime-watchtower")
    train = train_for(ctx, name="arthexis/gway-remote")
    row = {**train.manifest["components"][0], "activation_targets": ["gway-001", "watchtower"]}
    owner = ctx["actor"]
    common = {"repository": row["repository"], "revision": "d"*40,
              "runtime_state": "healthy", "observed_at": timezone.now().isoformat()}
    node = {**common, "target": "gway-001", "probe": "mcp_pinned_process"}
    watch = {**common, "target": "watchtower", "probe": "watchtower_pinned_processes"}
    repository_runtime.ingest(actor=owner, rows=[node])
    assert [p["target"] for p in repository_runtime.component_activation(row, "d"*40, 1)] == ["gway-001"]
    repository_runtime.ingest(actor=owner, rows=[watch])
    assert [p["target"] for p in repository_runtime.component_activation(row, "d"*40, 1)] == [
        "gway-001", "watchtower"]
    repository_runtime.ingest(actor=owner, rows=[{**watch, "revision": None, "runtime_state": "unknown",
                                                "observed_at": timezone.now().isoformat()}])
    assert [p["target"] for p in repository_runtime.component_activation(row, "d"*40, 1)] == ["gway-001"]
