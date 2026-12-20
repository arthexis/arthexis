"""Owner control plane, legacy route rejection and generic CRUD fences."""

from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib import admin
from django.contrib.auth.models import User
from django.test import Client, RequestFactory
from django.urls import reverse

from apps.base.models import SchemaGeneration
from apps.governance.services import bootstrap_owner, recover_owner_locally

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    user = django_user_model.objects.create_superuser(username="admin-owner")
    bootstrap_owner(actor=user)
    return user


def test_owner_only_admin_and_public_boundary(owner, django_user_model):
    client = Client()
    workspace = reverse("admin:demand-workspace")
    assert workspace == "/workbench/workspace/"
    assert client.get(workspace).status_code == 302
    for actor in (django_user_model.objects.create_user(username="ordinary"),
                  django_user_model.objects.create_superuser(username="unrelated")):
        client.force_login(actor)
        assert client.get(workspace).status_code == 403
        assert client.get(reverse("admin:index")).status_code == 302
    client.force_login(owner)
    assert b"Arthexis Administration" in client.get(reverse("admin:index")).content
    response = client.get(workspace)
    assert response.status_code == 200
    assert b"Arthexis Administration" in response.content
    assert "no-store" in response["Cache-Control"]
    for url in ("/workspace/", "/workspace/designer/", "/workspace/designer/1/",
                "/workspace/workflow/1/", "/workspace/workflow/1/command/",
                "/workspace/context/workspace/1/"):
        assert client.get(url).status_code == 404
        assert client.post(url, {"operation": "limit", "limit": 99}).status_code == 404
    assert client.get("/health/").status_code == 200
    new_owner = django_user_model.objects.create_superuser(username="new-owner")
    recover_owner_locally(owner_id=new_owner.pk, expected_epoch=1)
    assert client.get(workspace).status_code == 403
    client.force_login(new_owner)
    assert client.get(workspace).status_code == 200


def test_native_admin_records_cannot_mutate(owner):
    request = RequestFactory().get("/workbench/")
    request.user = owner
    for model, model_admin in admin.site._registry.items():
        assert not model_admin.has_add_permission(request), model
        assert not model_admin.has_change_permission(request), model
        assert not model_admin.has_delete_permission(request), model
        assert not model_admin.get_actions(request), model
    client = Client()
    client.force_login(owner)
    marker = SchemaGeneration.objects.first()
    count = SchemaGeneration.objects.count()
    assert client.post(reverse("admin:base_schemageneration_add"), {"generation": 99}).status_code == 403
    if marker:
        url = reverse("admin:base_schemageneration_change", args=(marker.pk,))
        assert client.post(url, {"generation": 99}).status_code == 403
        assert client.post(reverse("admin:base_schemageneration_delete", args=(marker.pk,))).status_code == 403
    assert SchemaGeneration.objects.count() == count
    assert client.post(reverse("admin:auth_user_change", args=(owner.pk,)), {"is_superuser": False}).status_code == 403
    assert User.objects.get(pk=owner.pk).is_superuser


def test_admin_command_requires_csrf(owner):
    client = Client(enforce_csrf_checks=True)
    client.force_login(owner)
    assert client.post(reverse("admin:demand-workspace"), {"operation": "limit"}).status_code == 403
    assert client.post(reverse("admin:workflow-command", args=(1,)), {"phase": "commit"}).status_code == 403


def test_workbench_login_and_retired_admin_path():
    client = Client()
    assert reverse("admin:login") == "/workbench/login/"
    response = client.get("/workbench/", follow=True)
    assert response.status_code == 200
    assert b"Arthexis Administration" in response.content
    assert "no-store" in response["Cache-Control"]
    for path in ("/admin", "/admin/", "/admin/login/", "/admin/password_change/"):
        assert client.get(path).status_code == 404


@pytest.mark.parametrize("public_web", [False, True])
def test_anonymous_operational_views_preserve_login_destination(settings, public_web):
    settings.PUBLIC_WEB = public_web
    client = Client(enforce_csrf_checks=True)
    # Exercise both the central Workbench routes and ModelAdmin extensions.
    for name, args in (
        ("workbench-products", ()),
        ("workbench-product-architecture", ("fixture",)),
        ("workbench-search", ()),
        ("demand-workspace", ()),
        ("demand-drive-pull", (2,)),
        ("demand-drive-story", (13,)),
        ("demand-drive-inspect", ("0f404c2d-9246-42c6-a502-d0e68e06b452",)),
        ("demand-drive-operations", ()),
        ("demand-drive-issue", ()),
        ("demand-drive-list", ()),
        ("workflow-monitor", (1,)),
        ("workflow-command", (1,)),
        ("context-export", ("workspace", 1)),
        ("capability-inventory", ()),
        ("demand_product_operations", ()),
        ("demand_dependencysnapshot_explore", ()),
        ("demand_portfoliosnapshot_map", ()),
        ("demand_releasetrain_operations", ()),
    ):
        target = reverse("admin:" + name, args=args) + "?action=review&source=fixture%20value"
        for request in (client.get, client.head):
            response = request(target, secure=True)
            assert response.status_code == 302, name
            location = urlsplit(response.url)
            assert not location.netloc
            assert location.path == reverse("admin:login")
            assert parse_qs(location.query) == {"next": [target]}
            assert "no-store" in response["Cache-Control"]

    # CSRF rejection is not a missing-authentication error and must remain 403.
    assert client.post(reverse("admin:demand-workspace"), {"operation": "limit"},
                       secure=True).status_code == 403
