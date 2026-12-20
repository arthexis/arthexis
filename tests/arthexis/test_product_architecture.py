from uuid import uuid4
import pytest
from django.urls import reverse
from apps.demand import products, dependency_graph as graph, dependency_extract
from apps.demand.models import Repository, DependencySnapshot
from apps.governance.services import bootstrap_owner
from django.utils import timezone

pytestmark = pytest.mark.django_db


def test_architecture_navigation_and_snapshot(client, django_user_model):
    owner = django_user_model.objects.create_superuser(username="architecture-owner")
    bootstrap_owner(actor=owner)
    a,b = [Repository.objects.create(provider="github-inventory-v1", external_id=i,
           name=f"example/repo-{i}", enabled=False, status="inventory-only") for i in (1,2)]
    products.revise(actor=owner, key="pilot", expected_revision=0, command_id=uuid4(), name="Pilot",
        lifecycle="active", metadata={}, components=[{"key":"core","repository_id":a.pk,"role":"core","purpose":"Main service"}])
    url=reverse("admin:workbench-product-architecture", args=["pilot"])
    assert client.get(url).status_code==302
    client.force_login(owner)
    assert url.encode() in client.get(reverse("admin:workbench-products")).content
    assert b"No dependency snapshot captured yet" in client.get(url).content
    evidence=dependency_extract.extract(actor=owner, repository_id=a.pk, source_revision="a"*40,
        observed_at=timezone.now().isoformat().replace("+00:00","Z"),
        files=[{"path":"requirements.txt","content":"lib @ https://github.com/example/repo-2.git@v1"}])
    graph.capture(actor=owner, expected_number=0, command_id=uuid4(), coverage=[evidence["coverage"]], edges=evidence["edges"])
    response=client.get(url+"?utm_source=chatgpt.com")
    assert response.status_code==200 and "no-store" in response["Cache-Control"]
    assert b"Main service" in response.content and b"cross-product" in response.content
    assert b"example/repo-2" in response.content and b"Partial" in response.content
    assert len(response.context["relationships"])==1
    assert client.get(url+"?next=https://example.invalid").status_code==400
    assert client.get(reverse("admin:workbench-product-architecture",args=["absent"])).status_code==404
    assert client.post(url,{}).status_code==405
    assert DependencySnapshot.objects.count()==1 and not Repository.objects.filter(enabled=True).exists()


def test_architecture_diagram_and_target_receipts(client, django_user_model):
    from apps.demand.repository_deployment import ingest
    from datetime import timedelta

    owner = django_user_model.objects.create_superuser(username="architecture-deployment-owner")
    bootstrap_owner(actor=owner)
    a = Repository.objects.create(provider="github-inventory-v1", external_id=123,
        name="arthexis/gway-lcd-sound", enabled=False, status="inventory-only")
    b = Repository.objects.create(provider="github-inventory-v1", external_id=124,
        name="example/external", enabled=False, status="inventory-only")
    products.revise(actor=owner, key="pilot", expected_revision=0, command_id=uuid4(), name="Pilot",
        lifecycle="active", metadata={}, components=[{"key":"core","repository_id":a.pk}])
    now=timezone.now()
    evidence=dependency_extract.extract(actor=owner, repository_id=a.pk, source_revision="a"*40,
        observed_at=now.isoformat().replace("+00:00","Z"),
        files=[{"path":"requirements.txt","content":"lib @ https://github.com/example/external.git@v1"}])
    graph.capture(actor=owner, expected_number=0, command_id=uuid4(), coverage=[evidence["coverage"]], edges=evidence["edges"])
    success={"application":"lcd_sound","external_id":123,"target":"gway-001","request_id":uuid4().hex,
             "revision":"a"*40,"state":"succeeded","exit_code":0,
             "finished_at":(now-timedelta(hours=2)).isoformat(),"declaration_sha256":"c"*64}
    failure={**success,"request_id":uuid4().hex,"revision":"b"*40,"state":"failed","exit_code":1,
             "finished_at":(now-timedelta(hours=1)).isoformat()}
    other={**success,"request_id":uuid4().hex,"target":"gway-005"}
    ingest(actor=owner,rows=[success,failure,other])
    client.force_login(owner)
    response=client.get(reverse("admin:workbench-product-architecture",args=["pilot"]))
    assert response.status_code==200
    assert response.context["diagram"]["available"]
    assert len(response.context["diagram"]["links"])==1
    assert response.context["diagram"]["nodes"][1]["external"]
    rows=response.context["deployments"]
    assert len(rows)==2 and rows[0]["success"]==success and rows[0]["attempt"]==failure
    assert rows[1]["success"]==other
    assert b"current runtime health" in response.content
    assert b"architecture-arrow" in response.content
    assert not Repository.objects.filter(enabled=True).exists()


def test_large_diagram_is_explicitly_unavailable():
    from apps.demand.architecture_diagram import diagram

    edges=[{"consumer_key":f"repository:{i}","consumer":str(i),
            "supplier_key":"repository:99","supplier":"supplier"} for i in range(1,22)]
    assert diagram(edges,set()) == {"available":False,"too_large":True}
