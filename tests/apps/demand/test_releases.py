from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration import services as config
from apps.configuration.codec import ConfigurationError
from apps.demand import products, releases
from apps.demand.models import Package, ProductRelease, PullRequest, ReleaseInstallation, Repository
from apps.governance.services import GovernanceConflict
from tests.apps.deployments.test_plans import (
    CANARY, DESIRED, _freeze, _ingest, _prepare, _probe, setup,
)

pytestmark = pytest.mark.django_db


def _release(setup):
    owner, _ = setup
    args = _prepare(setup)
    plan, _ = _freeze(args)
    repo = Repository.objects.get(external_id=11)
    products.revise(actor=owner, key="service", expected_revision=0, command_id=uuid4(),
                    name="Service", lifecycle="active", components=[{"key": "server", "repository_id": repo.pk}],
                    metadata={})
    package = Package.objects.get(pk=args["package_id"])
    pull = PullRequest.objects.get(pk=args["pull_id"])
    artifact = {"component": "server", "key": "wheel", "sha256": "e" * 64,
                "source_revision": DESIRED, "package_decision_id": package.decisions.order_by("-sequence").first().pk,
                "pull_observation_id": pull.latest_id}
    command = dict(actor=owner, key="service", expected_revision=1, version="1.0.0",
                   command_id=uuid4(), artifacts=[artifact])
    return command, plan


def test_release_and_installation_are_distinct_claims(setup, monkeypatch):
    command, plan = _release(setup)
    owner = command["actor"]
    result = releases.declare(**command)
    assert releases.declare(**command) == result
    assert releases.describe(actor=owner, release_id=result["release_id"]) == result
    artifact = result["artifacts"][0]
    assert result["artifact_evidence"] == "declared_digest_not_binary_verification"
    lineage = releases.lineage(actor=owner, artifact_id=artifact["id"])
    assert lineage["package_id"] == plan.package_id and lineage["issue_ids"] == []
    args = dict(actor=owner, artifact_id=artifact["id"], plan_id=plan.pk, target=CANARY, command_id=uuid4())
    link = releases.link_installation(**args)
    assert releases.link_installation(**args) == link
    assert not releases.installation(actor=owner, installation_id=link)["desired_activated"]
    _ingest(owner, "probe", _probe("fixture-service", activated=DESIRED))
    state = releases.installation(actor=owner, installation_id=link)
    assert state["desired_activated"] and not state["artifact_digest_verified"]
    now = timezone.now()
    monkeypatch.setattr(timezone, "now", lambda: now + timedelta(minutes=16))
    stale = releases.installation(actor=owner, installation_id=link)
    assert stale["observation"]["status"] == "stale" and not stale["desired_activated"]
    assert stale["historical"]["activated_revision"] == DESIRED


def test_release_rejects_mismatched_evidence_and_replay(setup, django_user_model):
    command, plan = _release(setup)
    artifact = command["artifacts"][0]
    with pytest.raises(ConfigurationError):
        releases.declare(**{**command, "artifacts": [{**artifact, "source_revision": "f" * 40}]})
    assert ProductRelease.objects.count() == 0
    result = releases.declare(**command)
    with pytest.raises(GovernanceConflict):
        releases.declare(**{**command, "artifacts": [{**artifact, "sha256": "f" * 64}]})
    with pytest.raises(ConfigurationError):
        releases.link_installation(actor=command["actor"], artifact_id=result["artifacts"][0]["id"],
                                   plan_id=plan.pk, target="fixture-secondary", command_id=uuid4())
    assert ReleaseInstallation.objects.count() == 0
    other = django_user_model.objects.create_superuser(username="not-owner")
    with pytest.raises(PermissionDenied):
        releases.describe(actor=other, release_id=result["release_id"])


def test_metadata_uses_published_scalar_schema(setup):
    owner, _ = setup
    draft = config.create_definition(actor=owner, key="product-metadata", document={
        "schema_version": 1, "kind": "record", "fields": [
            {"id": "priority", "type": "integer", "required": True},
            {"id": "channel", "type": "string", "default": "stable"},
        ],
    })
    draft = config.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    schema = config.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    args = dict(actor=owner, key="typed", expected_revision=0, command_id=uuid4(),
                name="Typed", lifecycle="planned", components=[], metadata_schema_id=schema.pk)
    with pytest.raises(ConfigurationError):
        products.revise(**args, metadata={"priority": True})
    with pytest.raises(ConfigurationError):
        products.revise(**{**args, "metadata_schema_id": None}, metadata={"priority": 1})
    result = products.revise(**args, metadata={"priority": 1})
    assert result["metadata"] == {"priority": 1, "channel": "stable"}
    assert result["metadata_schema_id"] == schema.pk


def test_retirement_blocks_new_installation_assignment(setup):
    from apps.demand.models import RepositoryRetirement

    command, plan = _release(setup)
    owner = command["actor"]
    result = releases.declare(**command)
    repo = Repository.objects.get(external_id=11)
    RepositoryRetirement.objects.create(repository=repo, command_id=uuid4(),
        actor=owner, owner_epoch=1, plan={}, digest="a"*64, state="uncertain")
    with pytest.raises(GovernanceConflict, match="Retiring or retired"):
        releases.link_installation(actor=owner, artifact_id=result["artifacts"][0]["id"],
            plan_id=plan.pk, target=CANARY, command_id=uuid4())
    assert ReleaseInstallation.objects.count() == 0
