"""Package UI and MCP project canonical multirepository evidence."""
from datetime import timedelta

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils import timezone

from apps.configuration.codec import canonical_json
from apps.demand.models import PackageDecision
from apps.governance.services import recover_owner_locally
from apps.integrations import operations
from arthexis.workbench_packages import packages, package_detail
from tests.apps.demand.test_changes import (
    setup, _line, _link, observe, payload, _review, _accept,
)  # noqa: F401

pytestmark = pytest.mark.django_db


def test_multirepo_detail_tracks_canonical_acceptance(setup, client):
    owner, _, package = setup
    line = _line(setup)
    for repo, external_id in ((11, 101), (22, 102)):
        pull = observe(owner, payload(repo=repo, external_id=external_id)).pull
        _link(setup, line, pull)
    _review(setup)
    _accept(setup)
    before = PackageDecision.objects.count()
    data = package_detail(actor=owner, package_id=package.pk)
    assert data["decision"] == "accepted" and data["decision_current"]
    assert data["merged"] and not data["provider_authority"]
    assert "approval_digest" not in data
    assert {p["repository_name"] for p in data["evidence"]["lines"][0]["pulls"]} == {
        "example/one", "example/two",
    }
    assert operations.call(owner, "arthexis_development_package_detail",
                           {"package_id": package.pk}) == data
    url = reverse("admin:workbench-package-detail", args=(package.pk,))
    assert client.get(url).status_code == 302
    client.force_login(owner)
    response = client.get(url)
    assert response.status_code == 200
    assert response.context["snapshot"] == data
    assert b"example/one" in response.content and b"example/two" in response.content
    assert "no-store" in response["Cache-Control"]
    assert client.post(url).status_code == 405
    observe(owner, payload(repo=11, external_id=101, state="open", head="d"*40,
                           stamp=timezone.now()-timedelta(seconds=1)))
    changed = package_detail(actor=owner, package_id=package.pk)
    assert not changed["decision_current"] and not changed["merged"]
    assert changed["decision"] == "accepted"
    assert PackageDecision.objects.count() == before


def test_catalog_owner_and_cursor(setup, client, django_user_model):
    owner, _, package = setup
    data = packages(actor=owner, after_id=0)
    assert [row["id"] for row in data["rows"]] == [package.pk]
    assert operations.call(owner, "arthexis_development_packages", {"after_id": 0}) == data
    assert packages(actor=owner, after_id=package.pk)["rows"] == []
    client.force_login(owner)
    url = reverse("admin:workbench-packages")
    page = client.get(url)
    assert page.context["snapshot"] == data
    assert reverse("admin:demand_releasetrain_changelist") in page.content.decode()
    assert f"Package #{package.pk}" in page.content.decode()
    assert f"Request #{package.demand_id}" in page.content.decode()
    assert client.get(url, {"after_id": -1}).status_code == 400
    assert client.get(reverse("admin:workbench-package-detail", args=(999999,))).status_code == 409
    assert "approval_digest" not in canonical_json(data)
    successor = django_user_model.objects.create_superuser(username="successor")
    recover_owner_locally(owner_id=successor.pk, expected_epoch=1)
    with pytest.raises(PermissionDenied):
        packages(actor=owner, after_id=0)
    assert client.get(url).status_code == 403
    assert packages(actor=successor, after_id=0)["rows"] == data["rows"]
