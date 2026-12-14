import pytest
from django.urls import reverse

from tests.apps.demand.test_retirement import catalog

pytestmark = pytest.mark.django_db


def test_retirement_is_owner_only_and_disabled(client, catalog):
    owner, repo = catalog
    url = reverse("admin:workbench-retirement", args=[repo.pk])
    assert client.get(url).status_code == 403
    client.force_login(owner)
    response = client.get(url)
    assert response.status_code == 200
    assert b"Retire repository" in response.content and b"disabled" in response.content
    assert url.encode() in client.get(reverse("admin:workbench-products")).content
    assert client.post(url).status_code == 405
