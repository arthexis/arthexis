from datetime import timedelta, timezone as datetime_timezone
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.demand.models import Repository, RepositoryActivity
from apps.demand.repository_activity import catalog, ingest
from apps.demand.products import revise
from apps.governance.services import bootstrap_owner

pytestmark = pytest.mark.django_db


def test_catalog_activity(client):
    owner = get_user_model().objects.create_superuser(username="activity-owner")
    bootstrap_owner(actor=owner)
    a, b = [Repository.objects.create(provider="github-inventory-v1", external_id=i,
        name=f"example/repo-{i}", enabled=False, status="inventory-only") for i in (11, 22)]
    revise(actor=owner, key="example", expected_revision=0, command_id=uuid4(), name="Example",
           lifecycle="active", metadata={}, components=[
               {"key":"first","repository_id":a.pk,"role":"core","purpose":"Primary service"},
               {"key":"second","repository_id":b.pk,"role":"optional","purpose":"Optional peripheral"},
               {"key":"alias","repository_id":a.pk,"role":"supporting","purpose":"Shared interface"}])
    row = {"external_id":11,"name":a.name,"captured_at":timezone.now().isoformat(),
           "default_branch":"main","main_exists":True,"open_prs":4,"open_issues":7,
           "last_merge":(timezone.now()-timedelta(days=1)).isoformat(),
           "last_merge_pr":123,"merge_complete":True}
    ingest(actor=owner, rows=[row])
    ingest(actor=owner, rows=[row])
    assert RepositoryActivity.objects.count() == 1
    with pytest.raises(ConfigurationError):
        ingest(actor=owner, rows=[{**row,"open_prs":5}])
    result = catalog(actor=owner)["products"][0]
    assert result["total"] == 2 and result["coverage"] == 1
    assert [r["name"] for r in result["repositories"]] == [a.name, b.name]
    assert [c["role"] for c in result["repositories"][0]["classifications"]] == ["supporting", "core"]
    assert result["open_prs"] == 4 and result["open_issues"] == 7 and not result["complete"]
    assert result["last_merge"] == row["last_merge"]
    url = reverse("admin:workbench-products")
    assert client.get(url).status_code == 302
    other = get_user_model().objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        catalog(actor=other)
    client.force_login(owner)
    response = client.get(url)
    assert response.status_code == 200
    assert b"Partial" in response.content and b"No activity snapshot" in response.content
    assert b"Primary service" in response.content and b"Shared interface" in response.content
    assert b"Optional peripheral" in response.content and b"Optional" in response.content
    assert b"https://github.com/example/repo-11/pull/123" in response.content
    assert b'<details class="wb-product-toggle"><summary' in response.content
    assert b'<tr class="wb-repo-row"><td colspan="9">' in response.content
    assert "repositories — inspect activity".encode() not in response.content
    assert "no-store" in response["Cache-Control"]
    assert client.get(url, {"after_id":-1}).status_code == 400


@pytest.mark.parametrize("count", [0, 8])
def test_catalog_repository_count_links_have_distinct_accessible_names(client, count):
    owner = get_user_model().objects.create_superuser(username="count-link-owner")
    bootstrap_owner(actor=owner)
    repos = [
        Repository.objects.create(
            provider="github-inventory-v1", external_id=i, name=f"example/repo-{i}",
            enabled=False, status="inventory-only",
        )
        for i in (11, 22)
    ]
    revise(
        actor=owner, key="example", expected_revision=0, command_id=uuid4(),
        name="Example", lifecycle="active", metadata={},
        components=[{"key": f"repo-{repo.external_id}", "repository_id": repo.pk} for repo in repos],
    )
    now = timezone.now().isoformat()
    ingest(actor=owner, rows=[
        {"external_id": repo.external_id, "name": repo.name, "captured_at": now,
         "default_branch": "main", "main_exists": True, "open_prs": count,
         "open_issues": count, "last_merge": None, "last_merge_pr": None,
         "merge_complete": True}
        for repo in repos
    ])
    client.force_login(owner)
    response = client.get(reverse("admin:workbench-products"))
    assert response.status_code == 200
    for repo in repos:
        for path, kind in (("pulls", "pull requests"), ("issues", "issues")):
            link = (
                f'<a href="https://github.com/{repo.name}/{path}" '
                f'aria-label="{count} open {kind} for {repo.name}">{count}</a>'
            )
            assert response.content.count(link.encode()) == 1


def test_receipt_projection_and_sidebar(client):
    from apps.demand.repository_deployment import ingest as import_receipts
    from apps.demand.models import RepositoryDeployment

    owner = get_user_model().objects.create_superuser(username="receipt-owner")
    bootstrap_owner(actor=owner)
    repo = Repository.objects.create(provider="github-inventory-v1", external_id=44,
        name="arthexis/arthexis", enabled=False, status="inventory-only")
    revise(actor=owner, key="core", expected_revision=0, command_id=uuid4(), name="Core",
           lifecycle="active", metadata={}, components=[{"key":"core","repository_id":repo.pk}])
    revise(actor=owner, key="legacy", expected_revision=0, command_id=uuid4(), name="Legacy",
           lifecycle="retired", metadata={}, components=[])
    now = timezone.now().astimezone(datetime_timezone(timedelta(hours=-6))).replace(microsecond=123456)
    success = {"application":"arthexis", "external_id":44, "target":"ocpp-abb-1",
               "request_id":uuid4().hex, "revision":"b"*40, "state":"succeeded",
               "exit_code":0, "finished_at":(now-timedelta(hours=2)).isoformat(),
               "declaration_sha256":"c"*64}
    failure = {**success, "request_id":uuid4().hex, "state":"failed", "exit_code":4,
               "finished_at":(now-timedelta(hours=1)).isoformat()}
    assert import_receipts(actor=owner, rows=[success, failure])["created"] == 2
    assert import_receipts(actor=owner, rows=[success, failure])["created"] == 0
    with pytest.raises(ConfigurationError):
        import_receipts(actor=owner, rows=[{**success, "revision":"e"*40}])
    unknown_exit = {**failure, "request_id":uuid4().hex, "exit_code":None,
                    "finished_at":(now-timedelta(hours=3)).isoformat()}
    assert import_receipts(actor=owner, rows=[unknown_exit])["created"] == 1
    assert import_receipts(actor=owner, rows=[unknown_exit])["created"] == 0
    assert RepositoryDeployment.objects.get(request_id=unknown_exit["request_id"]).document["exit_code"] is None
    with pytest.raises(ConfigurationError):
        import_receipts(actor=owner, rows=[{**success, "request_id":uuid4().hex, "exit_code":None}])
    assert RepositoryDeployment.objects.count() == 3
    client.force_login(owner)
    url = reverse("admin:workbench-products")
    response = client.get(url, {"deployment":"failed", "sort":"deploy"})
    assert response.status_code == 200
    assert [r["key"] for r in response.context["page"]] == ["core"]
    row = response.context["page"][0]
    assert row["last_deploy"] == success and row["last_attempt"] == failure
    assert b"Latest attempt failed" in response.content
    assert b"Unclassified" in response.content
    assert b"Deploy target" in response.content and b"Deploy coverage" in response.content
    assert (now-timedelta(hours=2)).astimezone(datetime_timezone.utc).strftime("%Y-%m-%d %H:%M:%S").encode() in response.content
    assert (now-timedelta(hours=1)).astimezone(datetime_timezone.utc).strftime("%Y-%m-%d %H:%M:%S").encode() in response.content
    assert success["finished_at"].encode() not in response.content
    assert failure["finished_at"].encode() not in response.content
    assert b"Filters and sort" in response.content
    assert client.get(url, {"lifecycle":"retired"}).context["page"][0]["key"] == "legacy"
    assert not list(client.get(url, {"work":"none"}).context["page"])
    assert not list(client.get(url, {"q":"not-found"}).context["page"])
    assert client.get(url, {"sort":"invalid"}).status_code == 400
    assert client.get(url+"?q=a&q=b").status_code == 400


def test_catalog_sync_manifest():
    import io
    import json
    from django.core.management import call_command, CommandError

    owner = get_user_model().objects.create_superuser(username="manifest-owner")
    bootstrap_owner(actor=owner)
    linked = Repository.objects.create(provider="github-inventory-v1", external_id=55,
        name="example/linked", enabled=False, status="inventory-only")
    Repository.objects.create(provider="github-inventory-v1", external_id=66,
        name="example/unlinked", enabled=False, status="inventory-only")
    revise(actor=owner, key="example", expected_revision=0, command_id=uuid4(), name="Example",
           lifecycle="active", metadata={}, components=[{"key":"core","repository_id":linked.pk}])
    out = io.StringIO()
    options = {"owner_id":owner.pk,"owner_epoch":1,"confirm_local_operator":True,"manifest":True}
    call_command("repository_activity", stdout=out, **options)
    rows = [{"name":linked.name,"external_id":55}]
    assert json.loads(out.getvalue()) == {"repositories":rows,"activity_repositories":rows,"owner_epoch":1}
    from apps.demand.models import RepositoryRetirement
    RepositoryRetirement.objects.create(repository=linked, command_id=uuid4(),
        actor=owner, owner_epoch=1, plan={}, digest="a"*64, state="uncertain")
    out = io.StringIO()
    call_command("repository_activity", stdout=out, **options)
    assert json.loads(out.getvalue()) == {"repositories":rows,"activity_repositories":[],"owner_epoch":1}
    with pytest.raises(CommandError):
        call_command("repository_activity", **{**options,"owner_epoch":2})
    with pytest.raises(CommandError):
        call_command("repository_activity", **{**options,"confirm_local_operator":False})
