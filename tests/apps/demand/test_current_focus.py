from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.demand import current_focus, workspace
from apps.demand.models import CurrentFocus, Issue, IssueLink, Repository
from apps.demand.tetradic_focus import VisibilityEvidence
from apps.governance.services import GovernanceConflict, recover_owner_locally
from tests.apps.demand.test_workspace import make_request, reserve, setup, version

pytestmark = pytest.mark.django_db


def _item(repo, *, demand=None, public=True):
    return {"repository_id": repo.pk, "polarity": "daga", "weight": 80,
            "public": public, "demand_id": demand.pk if demand else None}


def _repo(name, external_id, provider="github"):
    return Repository.objects.create(name=name, external_id=external_id, provider=provider)


def _visible(repo, now):
    return VisibilityEvidence(repo.external_id, repo.name, "public", now, False)


def test_replacement_is_owner_only_versioned_and_current_only(setup, django_user_model):
    owner, _, _ = setup
    repo = _repo("example/current", 1)
    other = django_user_model.objects.create_superuser(username="other")
    args = dict(actor=owner, expected_version=0, command_id=uuid4(), document=[_item(repo)])
    with pytest.raises(PermissionDenied):
        current_focus.replace(**{**args, "actor": other})
    one = current_focus.replace(**args)
    assert current_focus.replace(**args) == one
    assert one["version"] == 1
    with pytest.raises(GovernanceConflict):
        current_focus.replace(**{**args, "document": []})
    with pytest.raises(GovernanceConflict):
        current_focus.replace(**{**args, "command_id": uuid4()})
    with pytest.raises(PermissionDenied):
        current_focus.owner_context(actor=other)
    two = current_focus.replace(actor=owner, expected_version=1, command_id=uuid4(), document=[])
    assert two["version"] == 2 and two["document"] == []
    assert CurrentFocus.objects.count() == 1
    with pytest.raises(GovernanceConflict):
        current_focus.replace(**args)


def test_public_projection_filters_registry_visibility_and_owner_epoch(setup, django_user_model):
    owner, _, _ = setup
    real = _repo("example/real", 1)
    fixture = _repo("example/fixture", 2, "github-fixture-v1")
    private = _repo("example/private", 3)
    current_focus.replace(actor=owner, expected_version=0, command_id=uuid4(),
                          document=[_item(real), _item(fixture), _item(private, public=False)])
    now = timezone.now()
    evidence = [_visible(repo, now) for repo in (real, fixture, private)]
    assert [p["label"] for p in current_focus.public_context(evidence=evidence, now=now)["points"]] == ["real"]
    context = current_focus.owner_context(actor=owner)
    assert len(context["points"]) == 3
    assert len(context["menus"]) == 2
    assert "https://github.com/example/private/issues" in {
        link["href"] for menu in context["menus"] for link in menu["links"]
    }
    real.name = "example/renamed"
    real.save(update_fields=["name"])
    assert not current_focus.public_context(evidence=evidence, now=now)["points"]
    real.name = "example/real"
    real.save(update_fields=["name"])
    successor = django_user_model.objects.create_superuser(username="successor")
    recover_owner_locally(owner_id=successor.pk, expected_epoch=1)
    assert not current_focus.public_context(evidence=evidence, now=now)["points"]
    assert not current_focus.owner_context(actor=successor)["points"]


def test_bound_focus_exits_when_reservation_released(setup):
    owner, _, _ = setup
    repo = _repo("example/linked", 1)
    item, _ = make_request(setup)
    now = timezone.now()
    issue = Issue.objects.create(provider=repo.provider, external_id=1, repository=repo,
        number=1, title="fixture", state="open", remote_updated_at=now,
        observed_at=now, payload_digest="a" * 64)
    IssueLink.objects.create(demand=item, issue=issue)
    args = dict(actor=owner, expected_version=0, command_id=uuid4(), document=[_item(repo, demand=item)])
    with pytest.raises(ConfigurationError):
        current_focus.replace(**args)
    reservation = reserve(owner, item)
    current_focus.replace(**args)
    evidence = [_visible(repo, now)]
    assert current_focus.public_context(evidence=evidence, now=now)["points"]
    workspace.release(actor=owner, reservation_id=reservation.pk,
                      expected_version=version(owner), reason="Finished")
    assert not current_focus.public_context(evidence=evidence, now=now)["points"]


def test_admin_preview_requires_owner_and_is_not_cacheable(setup, client, django_user_model):
    owner, _, _ = setup
    repo = _repo("example/current", 1)
    current_focus.replace(actor=owner, expected_version=0, command_id=uuid4(), document=[_item(repo)])
    url = reverse("admin:demand_portfoliosnapshot_focus")
    assert client.get(url).status_code in (302, 403)
    client.force_login(django_user_model.objects.create_superuser(username="other-admin"))
    assert client.get(url).status_code == 403
    client.force_login(owner)
    response = client.get(url)
    assert response.status_code == 200
    assert "no-store" in response.headers["Cache-Control"]
    assert b"https://github.com/example/current/issues" in response.content
