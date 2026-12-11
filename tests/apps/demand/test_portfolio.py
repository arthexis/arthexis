from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.demand import dependency_graph, portfolio, strategy
from apps.demand.models import Issue, PortfolioSnapshot, Repository, StrategicRevision
from apps.governance.services import GovernanceConflict, bootstrap_owner
from tests.apps.demand.test_strategy import _args

pytestmark = pytest.mark.django_db


def test_portfolio_census_scoring_and_trajectory(django_user_model):
    owner = django_user_model.objects.create_superuser(username="portfolio-owner")
    bootstrap_owner(actor=owner)
    Repository.objects.bulk_create([
        Repository(external_id=i+1, name=f"fixture/repo-{i}", enabled=i != 5) for i in range(510)
    ])
    repo = Repository.objects.order_by("pk").first()
    Issue.objects.create(provider=repo.provider, external_id=1, repository=repo, number=1,
                         title="Unlinked work", state="open", remote_updated_at=timezone.now(),
                         observed_at=timezone.now(), payload_digest="a"*64)
    root = strategy.revise(**_args(owner, "initiative", "initiative"))
    first = strategy.revise(**_args(owner, "first", "investment", root["item_id"]))
    strategy.revise(**_args(owner, "second", "investment", root["item_id"]))
    revision = StrategicRevision.objects.get(item_id=first["item_id"])
    graph = dependency_graph.capture(actor=owner, expected_number=0, command_id=uuid4(), coverage=[], edges=[])
    policy = {"weights": {key: 0 for key in portfolio.FACTORS}, "x_axis": "effort", "y_axis": "value"}
    policy["weights"].update(value=60, effort=40)
    one = portfolio.revise_policy(actor=owner, expected_number=0, command_id=uuid4(), document=policy)
    factors = dict.fromkeys(portfolio.FACTORS)
    factors.update(value=90, effort=20)
    args = dict(actor=owner, expected_number=0, graph_id=graph["snapshot_id"], policy_id=one["policy_id"],
                command_id=uuid4(), assessments=[{"revision_id": revision.pk, "factors": factors,
                    "mandatory": False, "reason": "Fixture owner assessment"}])
    snapshot = portfolio.capture(**args)
    assert portfolio.capture(**args) == snapshot
    assert snapshot["repository_count"] == 510 and not snapshot["provider_census_verified"]
    offset, seen, observed = 0, set(), 0
    while offset is not None:
        page = portfolio.inspect(actor=owner, snapshot_id=snapshot["snapshot_id"], section="repositories", offset=offset)
        assert page["total"] == 510
        for entry in page["items"]:
            assert entry["repository_id"] not in seen
            seen.add(entry["repository_id"])
            observed += entry["work_counts"]["issue"]["observed"]
            assert entry["work_counts"]["issue"]["expected"] is None
            assert not entry["provider_complete"]
        offset = page["next_cursor"]
    assert len(seen) == 510 and observed == 1
    ranked = portfolio.rank(actor=owner, snapshot_id=snapshot["snapshot_id"])
    assert ranked["items"][0]["score_bp"] == 8600
    assert ranked["items"][1]["score_bp"] is None
    policy2 = {**policy, "weights": {**policy["weights"], "value": 20, "effort": 80}}
    two = portfolio.revise_policy(actor=owner, expected_number=1, command_id=uuid4(), document=policy2)
    alternate = portfolio.rank(actor=owner, snapshot_id=snapshot["snapshot_id"], alternate_policy_id=two["policy_id"])
    assert alternate["what_if"] and alternate["items"][0]["score_bp"] == 8200
    next_snapshot = portfolio.capture(**{**args, "expected_number": 1, "policy_id": two["policy_id"], "command_id": uuid4()})
    history = portfolio.trajectory(actor=owner, item_id=first["item_id"], limit=1)
    assert not history["items"][0]["policy_changed"]
    later = portfolio.trajectory(actor=owner, item_id=first["item_id"], offset=history["next_cursor"])
    assert later["items"][0]["policy_changed"] and later["items"][0]["snapshot_id"] == next_snapshot["snapshot_id"]
    with pytest.raises(GovernanceConflict):
        portfolio.capture(**{**args, "assessments": []})
    assert PortfolioSnapshot.objects.count() == 2
    other = django_user_model.objects.create_superuser(username="not-owner")
    with pytest.raises(PermissionDenied):
        portfolio.rank(actor=other, snapshot_id=snapshot["snapshot_id"])
    with pytest.raises(ConfigurationError):
        portfolio.revise_policy(actor=owner, expected_number=2, command_id=uuid4(),
                               document={**policy, "weights": dict.fromkeys(portfolio.FACTORS, 0)})
