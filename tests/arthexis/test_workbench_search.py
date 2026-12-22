"""Search exposes only bounded local metadata and fixed navigation."""
import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from apps.configuration.codec import ConfigurationError
from apps.demand.models import Repository
from apps.nodes.models import Node
from arthexis.workbench_search import search
from tests.apps.demand.test_changes import setup  # noqa: F401

pytestmark = pytest.mark.django_db


def test_navigation_and_exact_ids(setup, client, django_user_model):
    owner, _, package = setup
    data = search(actor=owner, query="")
    destinations = {item["url"] for item in data["navigation"]}
    assert reverse("admin:workbench-packages") in destinations
    assert reverse("admin:workbench-workflows") in destinations
    assert reverse("admin:workflow-designer-index") not in destinations
    assert reverse("admin:workbench-infrastructure") not in destinations
    assert not data["groups"]
    assert not data["provider_authority"]
    exact = search(actor=owner, query=str(package.pk))
    row = next(g for g in exact["groups"] if g["kind"] == "Packages")["rows"][0]
    assert row["url"] == reverse("admin:workbench-package-detail", args=(package.pk,))
    url = reverse("admin:workbench-search")
    assert client.get(url).status_code == 302
    client.force_login(owner)
    result = client.get(url, {"q": str(package.pk)})
    assert result.status_code == 200
    assert result.context["snapshot"] == exact
    assert "no-store" in result["Cache-Control"]
    assert client.post(url).status_code == 405
    assert client.get(url + "?q=a&q=b").status_code == 400
    assert client.get(url, {"next": "https://example.invalid"}).status_code == 400
    assert client.get(url, {"q": "x"*81}).status_code == 400
    other = django_user_model.objects.create_superuser(username="unrelated")
    with pytest.raises(PermissionDenied):
        search(actor=other, query="")


def test_bounded_metadata_and_no_external_links(setup):
    owner, _, _ = setup
    for i in range(7):
        Repository.objects.create(external_id=100+i, name=f"fixture/search-{i}")
    Node.objects.create(identifier="search-node", display_name="PRIVATE DISPLAY", role="control")
    data = search(actor=owner, query="search")
    repos = next(g for g in data["groups"] if g["kind"] == "Repositories")
    assert len(repos["rows"]) == 5 and repos["more"]
    assert "PRIVATE DISPLAY" not in str(data)
    assert all(row["url"].startswith("/workbench/") for group in data["groups"] for row in group["rows"])
    assert not any(g["rows"] for g in search(actor=owner, query="https://example.invalid")["groups"])
    for invalid in (True, "\n", "x"*81):
        with pytest.raises(ConfigurationError):
            search(actor=owner, query=invalid)
