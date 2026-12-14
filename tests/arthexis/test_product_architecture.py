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
    assert client.get(url).status_code==403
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
