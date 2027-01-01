from uuid import uuid4

import pytest

from apps.demand import dependency_graph as graph, releases, strategic_links, strategy
from django.utils import timezone

from apps.demand.models import Issue, ProductComponent, Repository
from tests.apps.demand.test_releases import _release
from tests.apps.demand.test_strategy import _args
from tests.apps.deployments.test_plans import setup

pytestmark = pytest.mark.django_db


def test_affected_release_and_reviewed_work_are_historical(setup):
    command, plan = _release(setup)
    owner = command["actor"]
    component = ProductComponent.objects.get()
    repo = Repository.objects.get(pk=component.repository_id)
    root = strategy.revise(**_args(owner, "initiative", "initiative"))
    investment = strategy.revise(**_args(owner, "investment", "investment", root["item_id"]))
    strategy.revise(**_args(owner, "feature", "feature", investment["item_id"]))
    strategic_links.replace(actor=owner, key="feature", revision=1, expected_link_revision=0,
        links=[{"kind": "component", "target_id": component.pk},
               {"kind": "demand", "target_id": plan.package.demand_id},
               {"kind": "package", "target_id": plan.package_id}],
        reason="Reviewed implementation links", command_id=uuid4())
    issue = Issue.objects.create(provider=repo.provider, external_id=909, repository=repo, number=909,
                                 title="Unlinked maintenance", state="open", remote_updated_at=timezone.now(),
                                 payload_digest="e"*64, observed_at=timezone.now())
    before = graph.capture(actor=owner, expected_number=0, command_id=uuid4(), coverage=[], edges=[])
    issue.state = "closed"
    issue.save(update_fields=["state"])
    release = releases.declare(**command)
    after = graph.capture(actor=owner, expected_number=1, command_id=uuid4(), coverage=[], edges=[])
    query = {"actor": owner, "root": f"repository:{repo.pk}", "limit": 100}
    old = graph.affected(snapshot_id=before["snapshot_id"], **query)
    current = graph.affected(snapshot_id=after["snapshot_id"], **query)
    identities = {(row["kind"], row["target_id"]) for row in current["items"]}
    assert ("release", release["release_id"]) in identities
    assert ("artifact", release["artifacts"][0]["id"]) in identities
    assert ("package", plan.package_id) in identities
    assert ("issue", issue.pk) in identities
    work = graph.inspect(actor=owner, snapshot_id=before["snapshot_id"], section="work")
    old_issue = next(row for row in work["items"] if row["kind"] == "issue" and row["native_id"] == issue.pk)
    assert old_issue["observation"]["state"] == "open"
    work = graph.inspect(actor=owner, snapshot_id=after["snapshot_id"], section="work")
    assert next(row for row in work["items"] if row["kind"] == "issue" and row["native_id"] == issue.pk)["observation"]["state"] == "closed"
    assert ("demand", plan.package.demand_id) in identities
    assert all(row["kind"] not in ("release", "artifact") for row in old["items"])
    strategic_links.replace(actor=owner, key="feature", revision=1, expected_link_revision=1,
                            links=[], reason="Supersede old association", command_id=uuid4())
    assert graph.affected(snapshot_id=after["snapshot_id"], **query) == current
