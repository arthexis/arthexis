"""User-facing navigation gate: follow links actually emitted by Workbench."""
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlencode
from uuid import uuid4

import pytest
from django.urls import reverse

from apps.demand.models import Repository
from apps.demand.products import revise
from apps.governance.services import bootstrap_owner

pytestmark = pytest.mark.django_db
EXTERNAL_ATTRIBUTION = "utm_source=chatgpt.com&utm_medium=referral"


class Links(HTMLParser):
    def __init__(self, response):
        super().__init__()
        self.urls = set()
        self.feed(response.content.decode(response.charset))

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href", "")
            if href.startswith("/workbench/"):
                self.urls.add(href)


def assert_navigation(client, origin, route, title, marker):
    """Follow a declared emitted link through real routing and middleware."""
    url = reverse(route)
    assert url in Links(origin).urls, (route, "missing navigation link")
    for suffix in ("", "?" + EXTERNAL_ATTRIBUTION):
        response = client.get(url + suffix, secure=True, follow=True)
        assert response.status_code == 200, (route, suffix, response.status_code)
        assert response.context["title"] == title
        assert marker in response.content
        assert "no-store" in response["Cache-Control"]
        assert not response.redirect_chain, (route, response.redirect_chain)


def test_workbench_navigation_gate(client, django_user_model):
    owner = django_user_model.objects.create_superuser(username="navigation-owner")
    bootstrap_owner(actor=owner)
    repository = Repository.objects.create(provider="github-inventory-v1", external_id=123,
        name="example/navigation", enabled=False, status="inventory-only")
    revise(actor=owner, key="navigation", expected_revision=0, command_id=uuid4(),
           name="Navigation fixture", lifecycle="active", metadata={},
           components=[{"key":"core","repository_id":repository.pk}])
    client.force_login(owner)
    origin = client.get(reverse("admin:index"), secure=True)
    assert origin.status_code == 200
    for retired in ("admin:workbench-infrastructure", "admin:workflow-designer-index"):
        assert reverse(retired).encode() not in origin.content
    for route, title, marker in (
        ("admin:workbench-products","Product catalog",b"Filters and sort"),
        ("admin:workbench-search","Search Workbench",b'role="search"'),
        ("admin:workbench-inbox","Work inbox",b"Work inbox"),
        ("admin:workbench-packages","Development packages",b"Development packages"),
        ("admin:workbench-workflows","Workflow monitor",b"Workflow monitor"),
    ):
        assert_navigation(client,origin,route,title,marker)

    products = reverse("admin:workbench-products")
    query = {"q":"navigation","sort":"name","direction":"asc","utm_source":"chatgpt.com"}
    response = client.get(products+"?"+urlencode(query),secure=True)
    assert response.status_code == 200
    assert [r["key"] for r in response.context["page"]] == ["navigation"]
    assert "utm_source" not in parse_qs(response.context["filter_query"])
    search = reverse("admin:workbench-search")
    result = client.get(search+"?q=Products&"+EXTERNAL_ATTRIBUTION,secure=True)
    assert result.status_code == 200
    assert any(row["url"]==products for row in result.context["snapshot"]["navigation"])
    for url in (products,search):
        for invalid in ("q=a&q=b","next=https://example.invalid","utm_authority=owner"):
            assert client.get(url+"?"+invalid,secure=True).status_code == 400
    client.logout()
    assert client.get(products+"?"+EXTERNAL_ATTRIBUTION,secure=True).status_code == 302
    assert client.get(search+"?"+EXTERNAL_ATTRIBUTION,secure=True).status_code == 302
