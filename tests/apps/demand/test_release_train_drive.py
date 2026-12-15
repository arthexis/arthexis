from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied

from apps.configuration.codec import ConfigurationError
from apps.demand import drive_operations, drives, release_trains
from apps.demand.models import Repository, StrategicRevision
from apps.governance.services import GovernanceConflict, recover_owner_locally
from tests.apps.demand.test_drives import context, prepare_args, setup

pytestmark = pytest.mark.django_db


def train_for(ctx):
    repo = Repository.objects.create(provider="github-inventory-v1", external_id=9001,
        name="arthexis/train-provider", status="inventory-only", enabled=False)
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
