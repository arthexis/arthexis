import pytest
from django.test import Client
from django.urls import reverse

from apps.demand.models import RepositoryRetirement
from apps.demand.retirement_queue import claim, complete
from apps.governance.services import GovernanceConflict
from tests.apps.demand.test_retirement import catalog

pytestmark = pytest.mark.django_db


def test_retirement_owner_confirmation_and_collector(catalog):
    owner, repo = catalog
    repo.name = "arthexis/disposable"
    repo.save(update_fields=["name"])
    client = Client(enforce_csrf_checks=True)
    url = reverse("admin:workbench-retirement", args=[repo.pk])
    assert client.get(url).status_code == 403
    client.force_login(owner)
    response = client.get(url)
    assert response.status_code == 200
    assert b"Retire repository" in response.content
    assert url.encode() in client.get(reverse("admin:workbench-products")).content
    payload = {"phase": "confirm", "digest": response.context["plan"]["digest"],
               "confirmation": repo.name}
    assert client.post(url, payload).status_code == 403
    payload["csrfmiddlewaretoken"] = client.cookies["csrftoken"].value
    assert client.post(url, {**payload, "confirmation": "wrong"}).status_code == 409
    assert client.post(url, payload).status_code == 302
    row = RepositoryRetirement.objects.get()
    assert row.state == "queued"
    job = claim(actor=owner, command_id=row.command_id)
    with pytest.raises(GovernanceConflict):
        claim(actor=owner, command_id=row.command_id)
    receipt = {**job, "status": 204, "verified_absent": True}
    assert complete(actor=owner, command_id=row.command_id, receipt=receipt)["state"] == "completed"
    assert complete(actor=owner, command_id=row.command_id, receipt=receipt)["state"] == "completed"
    repo.refresh_from_db()
    assert repo.status == "retired"
