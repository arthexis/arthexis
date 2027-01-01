from uuid import uuid4

import pytest
from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.demand import product_operations, products, release_support, releases, services
from apps.demand.models import Issue, Package, Repository
from apps.governance.services import GovernanceConflict
from tests.apps.demand.test_releases import _release
from tests.apps.deployments.test_plans import CANARY, setup

pytestmark = pytest.mark.django_db


def test_support_policy_and_historical_issue_membership(setup):
    command, plan = _release(setup)
    owner = command["actor"]
    release = releases.declare(**command)
    release_id = release["release_id"]
    artifact = release["artifacts"][0]
    args = dict(actor=owner, release_id=release_id, expected_revision=0, status="supported",
                reason="Stable release", command_id=uuid4())
    assert release_support.inspect(actor=owner, release_id=release_id)["effective_status"] == "unknown"
    first = release_support.revise(**args)
    assert release_support.revise(**args) == first
    with pytest.raises(GovernanceConflict):
        release_support.revise(**{**args, "status": "maintenance"})
    second = release_support.revise(**{**args, "expected_revision": 1, "status": "maintenance", "command_id": uuid4()})
    view = product_operations.call(actor=owner, operation="arthexis_support_inspect",
                                    arguments={"release_id": release_id, "after_number": 0, "limit": 1})
    assert view["latest"] == second and view["next_cursor"] == 1
    package = Package.objects.get(pk=plan.package_id)
    repo = Repository.objects.get(external_id=11)
    issue = Issue.objects.create(provider=repo.provider, external_id=990, repository=repo, number=990,
                                 title="Later association", state="open", remote_updated_at=timezone.now(),
                                 payload_digest="e" * 64, observed_at=timezone.now())
    services.link_issue(actor=owner, demand_id=package.demand_id, issue_id=issue.pk)
    assert releases.lineage(actor=owner, artifact_id=artifact["id"])["issue_ids"] == [issue.pk]
    assert product_operations.call(actor=owner, operation="arthexis_artifact_history",
        arguments={"artifact_id": artifact["id"], "after_link_id": 0, "limit": 50})["issue_links"] == []
    install_id = releases.link_installation(actor=owner, artifact_id=artifact["id"], plan_id=plan.pk,
                                            target=CANARY, command_id=uuid4())
    assert product_operations.call(actor=owner, operation="arthexis_installation_history",
        arguments={"installation_id": install_id, "after_id": 0, "limit": 50})["decisions"] == []
    assert product_operations.call(actor=owner, operation="arthexis_installation_describe",
        arguments={"installation_id": install_id})["artifact_digest_verified"] is False
    products.revise(actor=owner, key="service", expected_revision=1, command_id=uuid4(), name="Service",
                    lifecycle="retired", metadata={}, components=[])
    assert release_support.inspect(actor=owner, release_id=release_id)["effective_status"] == "unsupported"
    with pytest.raises(ConfigurationError):
        release_support.revise(**{**args, "expected_revision": 2, "command_id": uuid4()})
