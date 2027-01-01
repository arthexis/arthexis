from uuid import uuid4

import pytest

from apps.demand import product_operations, products, releases
from apps.demand.models import PullRequest, Repository
from apps.deployments import adapter
from tests.apps.deployments.test_adapter import (
    KEY, _advance, _decision, _dispatch, _finish, _queue, work,
)
from tests.apps.deployments.test_plans import CANARY, DESIRED, OLD, _ingest, _probe, setup

pytestmark = pytest.mark.django_db(transaction=True)


def test_history_preserves_accepted_rollback_to_other_revision(work):
    owner, plan, instance, args = work
    repo = Repository.objects.get(external_id=11)
    products.revise(actor=owner, key="service", expected_revision=0, command_id=uuid4(),
                    name="Service", lifecycle="active", components=[{"key": "server", "repository_id": repo.pk}],
                    metadata={})
    pull = PullRequest.objects.get(pk=args["pull_id"])
    result = releases.declare(actor=owner, key="service", expected_revision=1, version="1.0.0",
        command_id=uuid4(), artifacts=[{"component": "server", "key": "wheel", "sha256": "e" * 64,
        "source_revision": DESIRED, "package_decision_id": plan.package.decisions.order_by("-sequence").first().pk,
        "pull_observation_id": pull.latest_id}])
    link = releases.link_installation(actor=owner, artifact_id=result["artifacts"][0]["id"],
                                      plan_id=plan.pk, target=CANARY, command_id=uuid4())
    terminal = _finish(owner, _dispatch(owner, _queue(work)))
    _ingest(owner, "probe", _probe(KEY, activated=DESIRED))
    accepted = _decision(owner, terminal, "accepted")
    rollback = _decision(owner, terminal, "rollback")
    _advance(owner, instance)
    restored = _finish(owner, _dispatch(owner, _queue(work, action=adapter.ROLLBACK, decision_id=rollback.pk)))
    _ingest(owner, "probe", _probe(KEY, activated=OLD))
    restored_decision = _decision(owner, restored, "accepted")
    view = product_operations.call(actor=owner, operation="arthexis_installation_history",
                                  arguments={"installation_id": link, "after_id": 0, "limit": 2})
    assert [row["id"] for row in view["decisions"]] == [accepted.pk, rollback.pk]
    assert [row["matches_artifact_source"] for row in view["decisions"]] == [True, False]
    rest = releases.deployment_history(actor=owner, installation_id=link, after_id=view["next_cursor"])
    assert rest["decisions"][0]["id"] == restored_decision.pk
    assert rest["decisions"][0]["revision"] == OLD
    assert not releases.installation(actor=owner, installation_id=link)["desired_activated"]
