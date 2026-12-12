"""Workbench presentation must preserve the existing owner and domain boundaries."""

from unittest.mock import patch

import pytest
from django.test import Client
from django.urls import reverse

from apps.demand import workspace
from apps.demand.models import Repository
from apps.governance.services import bootstrap_owner


pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    user = django_user_model.objects.create_superuser(username="workbench-owner")
    bootstrap_owner(actor=user)
    return user


def test_overview_uses_bounded_local_projection(owner):
    Repository.objects.create(external_id=42, name="fixture/repository")
    c = Client()
    c.force_login(owner)
    with patch("apps.base.templatetags.workbench.workspace.dashboard",
               wraps=workspace.dashboard) as projection:
        response = c.get(reverse("admin:index"))
    projection.assert_called_once_with(actor=owner, limit=5)
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    for label in (b"Local development overview", b"Reserved workstreams", b"0 / 3",
                  b"fixture/repository", b"Stale or unavailable", b"Native model evidence",
                  b"No local demand recorded."):
        assert label in response.content
    assert b'id="nav-sidebar"' in response.content


def test_navigation_available_on_specialized_and_native_views(owner):
    c = Client()
    c.force_login(owner)
    for name in ("admin:demand-workspace", "admin:base_schemageneration_changelist"):
        response = c.get(reverse(name))
        assert response.status_code == 200
        assert b'id="nav-sidebar"' in response.content
        assert b"Development workspace" in response.content
        assert b"Strategic portfolio" in response.content
        assert b"Model evidence" in response.content


def test_unrelated_superuser_never_receives_dashboard_projection(owner, django_user_model):
    c = Client()
    for actor in (None, django_user_model.objects.create_superuser(username="other-admin")):
        if actor:
            c.force_login(actor)
        with patch("apps.base.templatetags.workbench.workspace.dashboard") as projection:
            response = c.get(reverse("admin:index"), follow=True)
        projection.assert_not_called()
        assert b"Local development overview" not in response.content
        assert b"Strategic portfolio" not in response.content
