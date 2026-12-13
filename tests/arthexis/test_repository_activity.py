from datetime import timedelta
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
               {"key":"first","repository_id":a.pk}, {"key":"second","repository_id":b.pk},
               {"key":"alias","repository_id":a.pk}])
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
    assert result["open_prs"] == 4 and result["open_issues"] == 7 and not result["complete"]
    assert result["last_merge"] == row["last_merge"]
    url = reverse("admin:workbench-products")
    assert client.get(url).status_code == 403
    other = get_user_model().objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        catalog(actor=other)
    client.force_login(owner)
    response = client.get(url)
    assert response.status_code == 200
    assert b"Partial" in response.content and b"No activity snapshot" in response.content
    assert b"https://github.com/example/repo-11/pull/123" in response.content
    assert "no-store" in response["Cache-Control"]
    assert client.get(url, {"after_id":-1}).status_code == 400
