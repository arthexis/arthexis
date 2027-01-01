"""Owner-bound ReleaseTrain lifecycle through the real typed MCP dispatcher."""
from copy import deepcopy
from datetime import timedelta
from uuid import uuid4

import pytest
from django.utils import timezone

from apps.demand.models import ReleaseTrain, ReleaseTrainInspection, ReleaseTrainDriveBinding, Repository
from apps.governance.services import link_account, revoke_account
from tests.apps.demand.test_drives import context
from tests.apps.demand.test_release_trains import capture, checks
from tests.apps.integrations.test_drive_provider import PRINCIPAL, provider
from tests.apps.integrations.test_drive_fixture import call, rpc
from tests.apps.workflows.test_services import setup

pytestmark = pytest.mark.django_db


def test_native_release_train_mcp_lifecycle(setup):
    ctx, _ = context(setup, "release-mcp")
    actor = ctx["actor"]
    account = link_account(actor=actor, provider="gway-remote", subject=PRINCIPAL)
    owner, read = provider(), provider(scope="read")
    repo = Repository.objects.create(provider="github-inventory-v1", external_id=9001,
                                     name="arthexis/pilot", enabled=False, status="inventory-only")
    document = {"schema": 2, "key": "pilot-train",
                "issue": {"repository": repo.name, "number": 9}, "transition": "Verify activation.",
                "components": [{"key": "pilot", "repository": repo.name,
                    "repository_id": repo.external_id, "pull_id": 9002, "number": 3,
                    "head": "a"*40, "base": "b"*40, "depends_on": [], "activation_targets": ["ocpp-abb-1"]}]}
    args = {"command_id": str(uuid4()), "document": document}
    declare = "release_train_declare"
    inspect = "release_train_inspect"
    describe = "release_train_describe"
    preview = "release_train_binding_preview"
    story = {"story_revision_id": ctx["story_revision_id"]}

    assert rpc(read, declare, args)["error"]["code"] == -32001
    assert rpc(provider("b"*24), declare, args)["error"]["code"] == -32001
    assert rpc(owner, declare, {**args, "principal": PRINCIPAL})["error"]["code"] == -32602
    bad = deepcopy(args)
    bad["document"]["components"][0].pop("activation_targets")
    assert rpc(owner, declare, bad)["error"]["code"] == -32602
    assert not ReleaseTrain.objects.exists()
    plan = call(owner, declare, args)
    assert call(owner, declare, args) == plan
    assert ReleaseTrain.objects.count() == 1 and not plan["execution_authorized"]
    assert rpc(owner, declare, {**args, "document": {**document, "transition": "changed"}})["error"]["code"] == -32002
    described = call(read, describe, {"key": document["key"]})
    assert described["manifest"] == document and described["historical"]
    assert described["manifest_digest"] == plan["manifest_digest"] and not described["execution_authorized"]

    link = call(read, preview, story)
    assert link["workflow_instance_ids"] == [ctx["workflow_instance_id"]]
    assert link["binding_id"] is None and not link["execution_authorized"]
    assert rpc(read, preview, {"story_revision_id": 999999})["error"]["code"] == -32002
    bind = {**story, "link_set_id": link["link_set_id"], "train_key": plan["key"],
            "expected_manifest_digest": plan["manifest_digest"], "command_id": str(uuid4())}
    binding = call(owner, "release_train_bind", bind)
    attached = call(read, preview, story)
    assert attached["binding_digest"] == binding["binding_digest"]
    assert attached["manifest_digest"] == plan["manifest_digest"]
    assert attached["train_key"] == plan["key"] and ReleaseTrainDriveBinding.objects.count() == 1

    capture(actor, document["components"][0])
    ci = checks(document)
    observation = {"key": plan["key"], "expected_manifest_digest": plan["manifest_digest"], "checks": ci}
    assert rpc(read, inspect, observation)["error"]["code"] == -32001
    assert rpc(owner, inspect, {**observation, "expected_manifest_digest": "0"*64})["error"]["code"] == -32002
    assert not ReleaseTrainInspection.objects.exists()
    green = call(owner, inspect, observation)
    assert green["source_checks"] == "reported_green"
    assert green["rollout"] == "unverified" and not green["execution_authorized"]
    assert green["components"][0]["activation_verified"] is False
    assert call(owner, inspect, observation) == green
    assert ReleaseTrainInspection.objects.count() == 1
    assert call(read, describe, {"key": plan["key"]})["inspection_digest"] == green["inspection_digest"]

    old_checks = deepcopy(ci)
    old_checks[0]["captured_at"] = (timezone.now() - timedelta(minutes=10)).isoformat().replace("+00:00", "Z")
    stale = call(owner, inspect, {**observation, "checks": old_checks})
    assert stale["source_checks"] == "unverified" and stale["components"][0]["ci"] == "stale"
    capture(actor, document["components"][0], head="c"*40)
    moved = call(owner, inspect, observation)
    assert moved["source_checks"] == "unverified" and moved["components"][0]["source"] == "revision_changed"
    revoke_account(actor=actor, account_id=account.pk, expected_version=1)
    assert rpc(owner, inspect, observation)["error"]["code"] == -32001
    assert rpc(read, describe, {"key": plan["key"]})["error"]["code"] == -32001
