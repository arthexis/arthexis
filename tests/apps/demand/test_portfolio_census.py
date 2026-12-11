from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.demand import dependency_graph as graph, portfolio, portfolio_candidates, portfolio_effort, portfolio_census as census
from apps.demand import strategic_links, strategy
from apps.demand.models import Issue, Repository, StrategicRevision
from apps.governance.services import bootstrap_owner
from tests.apps.demand.test_dependency_graph import cover, edge, stamp
from tests.apps.demand.test_strategy import _args

pytestmark = pytest.mark.django_db


def test_census_and_shared_work(django_user_model):
    owner = django_user_model.objects.create_superuser(username="portfolio-owner")
    bootstrap_owner(actor=owner)
    repos = [Repository.objects.create(external_id=i+1, name=f"fixture/{i}") for i in range(40)]
    a, b, c = repos[:3]
    issue = Issue.objects.create(provider=a.provider, external_id=100, repository=a, number=10,
        title="Shared work", state="open", remote_updated_at=timezone.now(), observed_at=timezone.now(), payload_digest="a"*64)
    root = strategy.revise(**_args(owner, "initiative", "initiative"))
    assessments = []
    for key, value in (("first", 80), ("second", 90)):
        investment = strategy.revise(**_args(owner, key, "investment", root["item_id"]))
        feature = strategy.revise(**_args(owner, key+"-feature", "feature", investment["item_id"]))
        strategic_links.replace(actor=owner, key=key+"-feature", revision=1, expected_link_revision=0,
            links=[{"kind": "issue", "target_id": issue.pk}], reason="Shared work", command_id=uuid4())
        revision = StrategicRevision.objects.get(item_id=investment["item_id"])
        factors = dict.fromkeys(portfolio.FACTORS)
        factors.update(value=value, effort=20)
        assessments.append({"revision_id": revision.pk, "factors": factors, "mandatory": False, "reason": "Fixture"})
    time = stamp()
    graph_view = graph.capture(actor=owner, expected_number=0, command_id=uuid4(),
                               coverage=[cover(a,time),cover(b,time)], edges=[edge(b,a,time)])
    policy = {"weights": dict.fromkeys(portfolio.FACTORS, 0), "x_axis": "effort", "y_axis": "value"}
    policy["weights"]["value"] = 100
    p = portfolio.revise_policy(actor=owner, expected_number=0, command_id=uuid4(), document=policy)
    snap = portfolio.capture(actor=owner, expected_number=0, graph_id=graph_view["snapshot_id"],
                             policy_id=p["policy_id"], command_id=uuid4(), assessments=assessments)
    result = portfolio_candidates.candidates(actor=owner, snapshot_id=snap["snapshot_id"])
    assert result["unique_candidate_count"] == 1 and result["linked_investment_reference_count"] == 2
    assert result["items"][0]["score_bp"] == 9000 and result["items"][0]["affected_repository_count"] == 1
    assert result["effort_total"] is None
    estimate_args = dict(actor=owner, snapshot_id=snap["snapshot_id"], kind="issue", native_id=issue.pk,
                         expected_number=0, effort_minutes=90, readiness="ready", reason="Owner estimated",
                         command_id=uuid4())
    estimate = portfolio_effort.revise(**estimate_args)
    assert portfolio_effort.revise(**estimate_args) == estimate
    ranked = portfolio_candidates.candidates(actor=owner, snapshot_id=snap["snapshot_id"],
                                             through_id=estimate["estimate_id"])
    assert ranked["effort_total"] == 90 and ranked["linked_investment_reference_count"] == 2
    assert ranked["items"][0]["action"] == "implement_issue"
    second = portfolio_effort.revise(**{**estimate_args, "expected_number": 1,
        "effort_minutes": 120, "readiness": "blocked", "command_id": uuid4()})
    assert portfolio_candidates.candidates(actor=owner, snapshot_id=snap["snapshot_id"],
        through_id=estimate["estimate_id"]) == ranked
    assert portfolio_candidates.candidates(actor=owner, snapshot_id=snap["snapshot_id"],
        through_id=second["estimate_id"])["items"][0]["action"] == "unblock"
    assert portfolio_effort.watermark(actor=owner, snapshot_id=snap["snapshot_id"])["through_id"] == second["estimate_id"]
    assert portfolio_effort.history(actor=owner, snapshot_id=snap["snapshot_id"], kind="issue",
        native_id=issue.pk)["total"] == 2
    def entry(repo, status="included", issues=0):
        return {"provider": repo.provider, "external_id": repo.external_id, "name": repo.name, "status": status,
                "reason": "Fixture census", "expected_issues": issues, "expected_pulls": 0}
    census_id = str(uuid4())
    args = dict(actor=owner, census_id=census_id, snapshot_id=snap["snapshot_id"], expected_total=4,
                number=1, previous_digest=census.ZERO, final=False, entries=[entry(a, issues=1),entry(b,"excluded")],
                command_id=uuid4())
    first = census.append(**args)
    assert census.append(**args) == first
    partial = census.inspect(actor=owner, census_id=census_id)
    assert not partial["fixture_enumeration_complete"]
    unknown = {**entry(c), "external_id": 999, "name": "fixture/unregistered"}
    args.update(number=2, previous_digest=first["digest"], final=True, entries=[entry(c,"failed"),unknown], command_id=uuid4())
    census.append(**args)
    page = census.inspect(actor=owner, census_id=census_id)
    next_page = census.inspect(actor=owner, census_id=census_id, offset=page["next_cursor"])
    assert page["fixture_enumeration_complete"] and not page["fixture_work_counts_reconciled"]
    assert page["union_total"] == 41 and not page["provider_census_verified"]
    statuses = {e["status"] for e in page["items"]+next_page["items"]}
    assert {"fixture_counts_match","excluded","failed","unregistered","missing_from_fixture"} <= statuses
    proof = census.verify_pages(actor=owner, census_id=census_id, manifest_digest=page["manifest_digest"],
                                page_digests=[page["page_digest"], next_page["page_digest"]])
    assert proof["manifest_transcript_verified"] and not proof["analysis_consumption_verified"]
    assert not census.verify_pages(actor=owner, census_id=census_id, manifest_digest=page["manifest_digest"],
                                  page_digests=[page["page_digest"]])["manifest_transcript_verified"]
    detail = census.partition_detail(actor=owner, census_id=census_id, repository_id=a.pk)
    assert detail["total"] == 1 and detail["items"][0]["native_id"] == issue.pk
    verified = census.verify_detail(actor=owner, census_id=census_id, repository_id=a.pk,
        manifest_digest=detail["manifest_digest"], page_digests=[detail["page_digest"]])
    assert verified["detail_transcript_verified"] and not verified["analysis_consumption_verified"]
    assert not census.verify_detail(actor=owner, census_id=census_id, repository_id=a.pk,
        manifest_digest=detail["manifest_digest"], page_digests=[])["detail_transcript_verified"]
    with pytest.raises(ConfigurationError):
        census.partition_detail(actor=owner, census_id=census_id, repository_id=999999)
    later = portfolio.capture(actor=owner, expected_number=1, graph_id=graph_view["snapshot_id"],
                             policy_id=p["policy_id"], command_id=uuid4(), assessments=assessments)
    client = Client()
    client.force_login(owner)
    response = client.get(reverse("admin:demand_portfoliosnapshot_map"),
                         {"snapshot_id": later["snapshot_id"], "item_id": result["items"][0]["investment_ids"][0]})
    assert response.status_code == 200 and b"Historical trajectory" in response.content
    assert len(response.context["trail_points"]) == 2 and len(response.context["trail_edges"]) == 1

    changed_policy = portfolio.revise_policy(actor=owner, expected_number=1, command_id=uuid4(), document=policy)
    changed = portfolio.capture(actor=owner, expected_number=2, graph_id=graph_view["snapshot_id"],
        policy_id=changed_policy["policy_id"], command_id=uuid4(), assessments=assessments)
    query = {"snapshot_id": changed["snapshot_id"], "item_id": result["items"][0]["investment_ids"][0]}
    response = client.get(reverse("admin:demand_portfoliosnapshot_map"), query)
    assert response.status_code == 200
    assert len(response.context["trail_points"]) == 3 and len(response.context["trail_edges"]) == 1
    unknown = [{**entry, "factors": {**entry["factors"], "effort": None}} for entry in assessments]
    fourth = portfolio.capture(actor=owner, expected_number=3, graph_id=graph_view["snapshot_id"],
        policy_id=changed_policy["policy_id"], command_id=uuid4(), assessments=unknown)
    fifth = portfolio.capture(actor=owner, expected_number=4, graph_id=graph_view["snapshot_id"],
        policy_id=changed_policy["policy_id"], command_id=uuid4(), assessments=assessments)
    response = client.get(reverse("admin:demand_portfoliosnapshot_map"), {**query, "snapshot_id": fifth["snapshot_id"]})
    assert response.status_code == 200
    assert len(response.context["trail_points"]) == 4 and len(response.context["trail_edges"]) == 1
    assert fourth["snapshot_id"] != fifth["snapshot_id"]

    visual_policy = {**policy, "visual": {"size": "value", "color": "score", "shape": "mandatory"}}
    visual = portfolio.revise_policy(actor=owner, expected_number=2, command_id=uuid4(), document=visual_policy)
    response = client.get(reverse("admin:demand_portfoliosnapshot_map"),
        {**query, "snapshot_id": fifth["snapshot_id"], "alternate_policy_id": visual["policy_id"]})
    assert response.status_code == 200
    assert {point["radius"] for point in response.context["points"]} == {17, 18}
    assert all(point["color"] == "#688c50" for point in response.context["points"])
    assert b"normalized owner factor" in response.content


    region_policy = {**visual_policy, "regions": {"x_split": 25, "y_split": 85,
        "labels": ["Explore", "Defer", "Accelerate", "Invest"]}}
    regional = portfolio.revise_policy(actor=owner, expected_number=3, command_id=uuid4(), document=region_policy)
    response = client.get(reverse("admin:demand_portfoliosnapshot_map"),
        {**query, "snapshot_id": fifth["snapshot_id"], "alternate_policy_id": regional["policy_id"]})
    assert response.status_code == 200
    assert response.context["regions"]["cx"] == 175 and response.context["regions"]["cy"] == 85
    assert {item["region"] for item in response.context["result"]["items"]} == {"Explore", "Accelerate"}
