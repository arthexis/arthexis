import pytest
from django.test import Client
from django.urls import reverse

from apps.demand.models import RepositoryRetirement
from apps.demand.github_work import reconcile
from django.utils import timezone
from apps.demand.retirement_queue import claim, complete
from apps.governance.services import GovernanceConflict
from tests.apps.demand.test_retirement import catalog

pytestmark = pytest.mark.django_db


def refresh(owner, repo, pulls=None):
    from apps.demand.github_work import scope
    request = scope(actor=owner, repository_id=repo.external_id)["refresh_id"]
    return reconcile(actor=owner, repository_id=repo.external_id, document={
        "id": repo.external_id, "name": repo.name, "captured_at": timezone.now().isoformat(),
        "issues": [], "open_pulls": pulls or [], "refresh_id": request})


def test_retirement_owner_confirmation_and_collector(catalog):
    owner, repo = catalog
    repo.name = "arthexis/disposable"
    repo.save(update_fields=["name"])
    client = Client(enforce_csrf_checks=True)
    url = reverse("admin:workbench-retirement", args=[repo.pk])
    assert client.get(url).status_code == 403
    client.force_login(owner)
    pending = client.get(url)
    assert not pending.context["plan"]["eligible"]
    request_id = pending.context["refresh_id"]
    refresh(owner, repo)
    response = client.get(url, {"refresh": request_id})
    assert response.status_code == 200
    assert b"Retire repository" in response.content
    assert url.encode() in client.get(reverse("admin:workbench-products")).content
    payload = {"phase": "confirm", "digest": response.context["plan"]["digest"],
               "confirmation": repo.name, "refresh_id": request_id}
    assert client.post(url, payload).status_code == 403
    payload["csrfmiddlewaretoken"] = client.cookies["csrftoken"].value
    assert client.post(url, {**payload, "confirmation": "wrong"}).status_code == 409
    assert client.post(url, payload).status_code == 302
    row = RepositoryRetirement.objects.get()
    assert row.state == "queued"
    with pytest.raises(GovernanceConflict, match="Refresh GitHub work"):
        claim(actor=owner, command_id=row.command_id)
    refresh(owner, repo)
    job = claim(actor=owner, command_id=row.command_id)
    with pytest.raises(GovernanceConflict):
        claim(actor=owner, command_id=row.command_id)
    receipt = {**job, "status": 204, "verified_absent": True}
    assert complete(actor=owner, command_id=row.command_id, receipt=receipt)["state"] == "completed"
    assert complete(actor=owner, command_id=row.command_id, receipt=receipt)["state"] == "completed"
    repo.refresh_from_db()
    assert repo.status == "retired"


def test_assignment_appearing_after_confirmation_blocks_claim(catalog):
    from apps.demand.models import RepositoryDeployment
    from apps.demand.retirement_queue import plan, request

    owner, repo = catalog
    repo.name = "arthexis/disposable"
    repo.save(update_fields=["name"])
    refresh(owner, repo)
    row = request(actor=owner, repository_id=repo.pk, expected_digest=plan(repo)["digest"],
                  confirmation=repo.name)
    refresh(owner, repo)
    RepositoryDeployment.objects.create(repository=repo,target="first",request_id="a"*32,
        finished_at=timezone.now(),succeeded=True,document={},digest="b"*64,actor=owner,owner_epoch=1)
    with pytest.raises(GovernanceConflict):
        claim(actor=owner, command_id=row.command_id)
    row.refresh_from_db()
    assert row.state == "queued"
