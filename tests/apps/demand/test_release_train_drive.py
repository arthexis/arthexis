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
    capture(ctx["actor"], row, head="c"*40)
    moved = advisory(ctx, handoff)
    assert moved["inspection_id"] == receipt.pk
    assert moved["components"][0]["source"] == "revision_changed"
    assert moved["next_action"] == "review_new_manifest"
    assert moved["execution_authorized"] is False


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
