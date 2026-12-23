"""Fixture coverage of existing authority, pairing and identity preservation."""
from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.governance import operator_sessions as ops
from apps.governance.models import BrowserPairing, GovernanceEvent, OwnerState
from apps.governance.services import authorize, bootstrap_owner, link_account, revoke_account
from apps.integrations.drive_provider import invoke

pytestmark = pytest.mark.django_db
PRINCIPAL = "a" * 24


@pytest.fixture
def enrolled(django_user_model, settings):
    settings.PUBLIC_WEB = True
    settings.SESSION_ENGINE = "django.contrib.sessions.backends.db"
    cache.clear()
    owner = django_user_model.objects.create_superuser(username="admin", email="owner@example.org",
                                                       password="fixture-owner-password")
    state = bootstrap_owner(actor=owner)
    account = link_account(actor=owner, provider="gway-remote", subject=PRINCIPAL)
    bound = ops.enroll(account_id=account.pk, expected_epoch=state.epoch, expected_version=account.version)
    return owner, account, bound


def approval(key, *, principal=PRINCIPAL, scope="execute"):
    return invoke(principal=principal, scope=scope, name="arthexis_browser_authenticate",
                  arguments={"challenge_id": str(key)})


def test_pairing_full_browser_and_mcp(enrolled):
    from apps.demand.models import Repository
    from apps.demand.products import revise

    owner, account, bound = enrolled
    repo = Repository.objects.create(
        provider="github-inventory-v1", external_id=44, name="example/catalog",
        enabled=False, status="inventory-only",
    )
    revise(actor=owner, key="catalog", expected_revision=0, command_id=uuid4(),
           name="Catalog fixture", lifecycle="active", metadata={},
           components=[{"key": "core", "repository_id": repo.pk}])
    browser = Client(enforce_csrf_checks=True)
    path = reverse("operator-login")
    assert browser.get(path).status_code == 200
    assert browser.post(path, {"action": "begin"}).status_code == 403
    csrf = browser.cookies["csrftoken"].value
    assert browser.post(path, {"action": "begin", "csrfmiddlewaretoken": csrf}).status_code == 200
    key = browser.session["operator_pair_key"]
    nonce = browser.session["operator_pair_nonce"]
    pair = BrowserPairing.objects.get(key=key)
    assert nonce != pair.browser_digest and ops.digest(nonce) == pair.browser_digest
    assert browser.post(path, {"action": "finish", "csrfmiddlewaretoken": csrf}).status_code == 403
    with pytest.raises(PermissionDenied):
        approval(key, scope="read")
    with pytest.raises(PermissionDenied):
        approval(key, principal="b" * 24)
    assert approval(key) == {"approved": True}
    assert approval(key) == {"approved": True}
    other = Client()
    assert other.post(path, {"action": "finish", "challenge_id": key}).status_code == 403
    response = browser.post(path, {"action": "finish", "csrfmiddlewaretoken": csrf})
    assert response.status_code == 302
    assert response.url == reverse("admin:workbench-products")
    catalog = browser.get(response.url)
    assert catalog.status_code == 200
    owner_links = (
        reverse("admin:demand_product_operations"),
        reverse("admin:demand_product_changelist"),
        reverse("admin:workbench-product-architecture", args=["catalog"]),
        reverse("admin:workbench-retirement", args=[repo.pk]),
    )
    assert b'https://github.com/example/catalog' in catalog.content
    for url in owner_links:
        assert f'href="{url}"'.encode() not in catalog.content
        assert browser.get(url).status_code == 403
    monitor = reverse("admin:workbench-workflows")
    assert monitor.encode() not in catalog.content
    assert browser.get(monitor).status_code == 403
    assert browser.get(reverse("admin:workflow-monitor", args=[1])).status_code == 403
    assert browser.get(reverse("admin:gway-account-rotation")).status_code == 403
    assert browser.post(response.url, {"csrfmiddlewaretoken": browser.cookies["csrftoken"].value}).status_code == 403
    assert browser.get(reverse("admin:password_change")).status_code == 403
    with pytest.raises(PermissionDenied):
        approval(key)
    with pytest.raises(PermissionDenied):
        ops.consume(challenge_id=key, nonce=nonce)
    for operation, channel in (("operator.browser.approve", "mcp"), ("operator.browser.login", "browser"),
                              ("repository.activity.list", "browser"), ("mcp.drive", "mcp")):
        assert GovernanceEvent.objects.filter(operation=operation, channel=channel,
            actor=owner, operator=bound.user).exists()
    assert not bound.user.has_usable_password() and not bound.user.is_superuser and not bound.user.email
    ops.revoke(binding_id=bound.pk, expected_epoch=1)
    assert browser.get(response.url).status_code == 403
    # Human login and canonical owner remain unaffected.
    human = Client()
    human.force_login(owner)
    human_catalog = human.get(response.url)
    assert human_catalog.status_code == 200
    for url in owner_links:
        assert f'href="{url}"'.encode() in human_catalog.content
    assert GovernanceEvent.objects.filter(operation="repository.activity.list",
                                         actor=owner, operator__isnull=True).exists()


def test_session_binding_expiration_and_account_revocation(enrolled):
    owner, account, bound = enrolled
    pair = ops.begin(nonce="test-original-session")
    with pytest.raises(PermissionDenied):
        ops.consume(challenge_id=str(pair.key), nonce="test-original-session")
    approval(pair.key)
    with pytest.raises(PermissionDenied):
        ops.consume(challenge_id=str(pair.key), nonce="other-session")
    pair = ops.consume(challenge_id=str(pair.key), nonce="test-original-session")
    assert ops.session_binding(user=bound.user, challenge_id=str(pair.key),
                               nonce="test-original-session").pk == bound.pk
    BrowserPairing.objects.filter(pk=pair.pk).update(consumed_at=timezone.now() - ops.SESSION_TTL)
    assert ops.session_binding(user=bound.user, challenge_id=str(pair.key),
                               nonce="test-original-session") is None
    expired = ops.begin(nonce="another-session")
    BrowserPairing.objects.filter(pk=expired.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
    with pytest.raises(PermissionDenied):
        approval(expired.key)
    pending = ops.begin(nonce="unrevoked")
    revoke_account(actor=owner, account_id=account.pk, expected_version=account.version)
    with pytest.raises(PermissionDenied):
        approval(pending.key)


def test_operator_no_direct_owner_or_delegation(enrolled):
    owner, account, bound = enrolled
    with pytest.raises(PermissionDenied):
        authorize(actor=bound.user, operation="admin.access", resource="admin")
    with ops.operator_context(bound, "browser"):
        with pytest.raises(PermissionDenied):
            authorize(actor=bound.user, operation="account.link", resource="instance")
    assert ops.enroll(account_id=account.pk, expected_epoch=1, expected_version=account.version).pk == bound.pk
    client = Client()
    client.force_login(bound.user)
    assert client.get(reverse("admin:workbench-products")).status_code == 403


def test_rename_preserves_owner_recovery_and_association(enrolled, django_user_model):
    owner, account, bound = enrolled
    state = OwnerState.objects.get(pk=1)
    renamed = ops.rename_human_owner(expected_epoch=state.epoch, expected_username="admin")
    assert renamed.pk == owner.pk and renamed.username == "arthexis"
    assert renamed.email == owner.email and renamed.check_password("fixture-owner-password")
    retired = django_user_model.objects.get(username="admin")
    assert not retired.is_active and not retired.is_superuser and not retired.has_usable_password()
    updated = OwnerState.objects.get(pk=1)
    assert (updated.owner_id, updated.epoch, updated.context_namespace) == (owner.pk, state.epoch, state.context_namespace)
    assert ops.valid_binding(bound, updated)
    assert Client().login(username="arthexis", password="fixture-owner-password")


def test_conflicting_case_variant_is_not_taken_over(enrolled, django_user_model):
    owner, account, bound = enrolled
    django_user_model.objects.create_user(username="intercal")
    with pytest.raises(PermissionDenied):
        ops.enroll(account_id=account.pk, expected_epoch=1, expected_version=account.version)
    django_user_model.objects.create_user(username="ADMIN")
    with pytest.raises(PermissionDenied):
        ops.rename_human_owner(expected_epoch=1, expected_username="admin")
    owner.refresh_from_db()
    assert owner.username == "admin"
