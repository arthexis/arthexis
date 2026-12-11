from uuid import uuid4

import pytest
from django.utils import timezone

from apps.demand import dependency_graph, portfolio, product_approval
from apps.demand.models import Issue, Repository
from tests.apps.demand.test_changes import observe, payload
from apps.governance.models import OwnerState
from apps.governance.services import bootstrap_owner
from apps.integrations.product_fixture import PortfolioCensusFixtureProvider
from apps.integrations.provider import FixturePrincipal
from tests.apps.integrations.test_context import _initialize, _rpc

pytestmark = pytest.mark.django_db


def test_full_fixture_census_and_partition_transcript(django_user_model):
    owner = django_user_model.objects.create_superuser(username="census-owner")
    bootstrap_owner(actor=owner)
    Repository.objects.bulk_create([Repository(external_id=i+1, name=f"fixture/{i}") for i in range(510)])
    first_repo = Repository.objects.order_by("pk").first()
    Issue.objects.bulk_create([Issue(provider=first_repo.provider, external_id=1000+i,
        repository=first_repo, number=i+1, title="Fixture issue", state="open",
        remote_updated_at=timezone.now(), observed_at=timezone.now(), payload_digest="a"*64) for i in range(310)])
    pulls = [observe(owner, {**payload(repo=first_repo.external_id, external_id=9001+i, state="open"),
                             "number": 311+i}) for i in range(36)]
    graph = dependency_graph.capture(actor=owner, expected_number=0, command_id=uuid4(), coverage=[], edges=[])
    document = {"weights": dict.fromkeys(portfolio.FACTORS, 0), "x_axis": "effort", "y_axis": "value"}
    document["weights"]["value"] = 100
    policy = portfolio.revise_policy(actor=owner, expected_number=0, command_id=uuid4(), document=document)
    snapshot = portfolio.capture(actor=owner, expected_number=0, graph_id=graph["snapshot_id"],
        policy_id=policy["policy_id"], command_id=uuid4(), assessments=[])
    state = OwnerState.objects.get(pk=1)
    fixture = PortfolioCensusFixtureProvider(FixturePrincipal(owner.pk, state.epoch, state.context_namespace))
    _initialize(fixture)

    def rpc(name, args):
        response = _rpc(fixture, "tools/call", {"name": name, "arguments": args})
        assert "error" not in response, response
        return response["result"]["structuredContent"]

    names = _rpc(fixture, "tools/list")["result"]["tools"]
    manifest = rpc("arthexis_operation_catalog", {})
    assert {op["id"]: op["input_schema"] for op in manifest["operations"]} == {tool["name"]: tool["inputSchema"] for tool in names}
    repos = list(Repository.objects.order_by("pk"))
    census_id, previous = str(uuid4()), "0"*64
    name = "arthexis_portfolio_census_append_identities"
    source_rows = ([{"kind": "issue", "external_id": 1000+i} for i in range(310)]
                   + [{"kind": "pull", "external_id": 9001+i} for i in range(36)])
    source_digest = dependency_graph._seal("portfolio-source-work-v1", source_rows)
    empty_digest = dependency_graph._seal("portfolio-source-work-v1", [])
    observed = timezone.now().isoformat().replace("+00:00", "Z")
    for offset in range(0, 510, 30):
        entries = [{"provider": r.provider, "external_id": r.external_id, "name": r.name,
                    "status": "included", "reason": "Explicit fixture", "expected_issues": 310 if r.pk == first_repo.pk else 0,
                    "expected_pulls": 36 if r.pk == first_repo.pk else 0,
                    "source_membership_digest": source_digest if r.pk == first_repo.pk else empty_digest,
                    "source_observed_at": observed} for r in repos[offset:offset+30]]
        args = {"census_id": census_id, "snapshot_id": snapshot["snapshot_id"], "number": offset//30+1,
                "expected_total": 510, "final": offset+30 == 510, "previous_digest": previous,
                "entries": entries, "command_id": str(uuid4())}
        preview = product_approval.preview(actor=owner, operation=name, arguments=args)
        approval = product_approval.approve(actor=owner, operation=name, arguments=args,
                                            expected_digest=preview["approval_digest"])
        previous = rpc(name, {**args, "approval_id": approval})["digest"]
    offset, seen, digests = 0, set(), []
    while offset is not None:
        page = rpc("arthexis_portfolio_census_inspect", {"census_id": census_id, "offset": offset, "limit": 30})
        assert page["fixture_enumeration_complete"] and page["fixture_work_counts_reconciled"]
        assert page["fixture_work_identities_reconciled"]
        assert all(item["source_membership_status"] == "match" for item in page["items"])
        assert not page["provider_census_verified"] and page["union_total"] == 510
        assert all(item["status"] == "fixture_counts_match" for item in page["items"])
        ids = {item["repository_id"] for item in page["items"]}
        assert not seen & ids
        seen.update(ids)
        digests.append(page["page_digest"])
        offset = page["next_cursor"]
    assert len(seen) == 510
    proof = rpc("arthexis_portfolio_census_verify", {"census_id": census_id,
        "manifest_digest": page["manifest_digest"], "page_digests": digests})
    assert proof["manifest_transcript_verified"] and not proof["analysis_consumption_verified"]
    manifest_digest = page["manifest_digest"]
    manifest_transcript = dependency_graph._seal("portfolio-manifest-transcript-v1", digests)
    detail_args = {"census_id": census_id, "repository_id": first_repo.pk, "limit": 30}
    offset, digests, work = 0, [], []
    while offset is not None:
        detail = rpc("arthexis_portfolio_partition_detail", {**detail_args, "offset": offset})
        assert detail["total"] == 346
        digests.append(detail["page_digest"])
        work.extend(detail["items"])
        offset = detail["next_cursor"]
    assert len({(item["kind"], item["native_id"]) for item in work}) == 346
    assert sum(item["kind"] == "issue" for item in work) == 310
    assert {item["native_id"] for item in work if item["kind"] == "pull"} == {p.pull_id for p in pulls}
    proof_args = {"census_id": census_id, "repository_id": first_repo.pk,
        "manifest_digest": detail["manifest_digest"], "page_digests": digests}
    proof = rpc("arthexis_portfolio_partition_verify", proof_args)
    assert proof["detail_transcript_verified"] and not proof["analysis_consumption_verified"]
    transcripts = {first_repo.pk: {"repository_id": first_repo.pk, "page_count": len(digests),
        "transcript_digest": dependency_graph._seal("portfolio-detail-transcript-v1", digests)}}
    assert not rpc("arthexis_portfolio_partition_verify", {**proof_args,
        "page_digests": list(reversed(digests))})["detail_transcript_verified"]
    empty = rpc("arthexis_portfolio_partition_detail", {"census_id": census_id,
        "repository_id": repos[-1].pk, "offset": 0, "limit": 30})
    assert empty["total"] == 0
    assert rpc("arthexis_portfolio_partition_verify", {"census_id": census_id,
        "repository_id": repos[-1].pk, "manifest_digest": empty["manifest_digest"],
        "page_digests": [empty["page_digest"]]})["detail_transcript_verified"]


    offset = 0
    while offset is not None:
        batch = rpc("arthexis_portfolio_partition_empty", {"census_id": census_id, "offset": offset, "limit": 30})
        assert batch["total"] == 509
        for entry in batch["items"]:
            pk = entry["repository_id"]
            assert pk not in transcripts
            transcripts[pk] = {"repository_id": pk, "page_count": 1,
                "transcript_digest": dependency_graph._seal("portfolio-detail-transcript-v1", [entry["page_digest"]])}
        offset = batch["next_cursor"]
    assert set(transcripts) == seen
    ordered = [transcripts[r.pk] for r in sorted(repos, key=lambda r: (r.provider, r.external_id))]
    args = {"census_id": census_id, "manifest_digest": manifest_digest,
            "manifest_transcript_digest": manifest_transcript,
            "detail_transcript_digest": dependency_graph._seal("portfolio-all-detail-transcripts-v1", ordered)}
    proof = rpc("arthexis_portfolio_census_verify_complete", args)
    assert proof["complete_local_transcript_verified"] and proof["fixture_work_counts_reconciled"]
    assert proof["fixture_work_identities_reconciled"]
    assert proof["local_partitions"] == 510 and proof["detail_pages"] == 521
    assert not proof["analysis_consumption_verified"] and not proof["provider_census_verified"]
    assert not rpc("arthexis_portfolio_census_verify_complete", {**args,
        "detail_transcript_digest": dependency_graph._seal("portfolio-all-detail-transcripts-v1", ordered[:-1])
    })["complete_local_transcript_verified"]


    # Separate mixed-failure scope: preserve partial and inaccessible partitions
    # rather than mistake complete transcript coverage for source completeness.
    mixed_id = str(uuid4())
    mixed = [{"provider": r.provider, "external_id": r.external_id, "name": r.name,
              "status": status, "reason": "Mixed source fixture",
              "expected_issues": 0, "expected_pulls": 0,
              "source_membership_digest": empty_digest, "source_observed_at": observed}
             for r, status in zip(repos[1:6], ("archived", "inaccessible", "failed", "stale", "unknown"))]
    args = {"census_id": mixed_id, "snapshot_id": snapshot["snapshot_id"], "number": 1,
            "expected_total": 6, "final": False, "previous_digest": "0"*64,
            "entries": mixed, "command_id": str(uuid4())}
    preview = product_approval.preview(actor=owner, operation=name, arguments=args)
    approval = product_approval.approve(actor=owner, operation=name, arguments=args,
                                        expected_digest=preview["approval_digest"])
    accepted = rpc(name, {**args, "approval_id": approval})
    assert rpc(name, {**args, "approval_id": approval}) == accepted
    page = rpc("arthexis_portfolio_census_inspect", {"census_id": mixed_id, "offset": 0, "limit": 30})
    assert not page["fixture_enumeration_complete"] and not page["fixture_work_identities_reconciled"]
    assert {"archived", "inaccessible", "failed", "stale", "unknown", "missing_from_fixture"} <= {entry["status"] for entry in page["items"]}
