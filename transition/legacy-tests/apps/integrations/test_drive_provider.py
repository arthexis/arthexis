"""Candidate GWay trusted-principal adapter acceptance."""
from uuid import uuid4

import pytest

from apps.demand.models import DriveAttempt
from apps.governance.services import link_account, recover_owner_locally, revoke_account, migrate_gway_operator_association
from apps.integrations.drive_provider import DriveProvider
from tests.apps.demand.test_drives import context, checkpoint
from tests.apps.integrations.test_context import _initialize
from tests.apps.integrations.test_drive_fixture import rpc, call
from tests.apps.workflows.test_services import setup

pytestmark = pytest.mark.django_db
PRINCIPAL = "a" * 24


def provider(principal=PRINCIPAL, scope="execute"):
    instance = DriveProvider(principal, scope)
    assert "result" in _initialize(instance)
    return instance


def test_owner_bound_candidate(setup, django_user_model):
    ctx, started = context(setup, "arthexis")
    owner = ctx["actor"]
    args = {k: v for k, v in ctx.items() if k != "actor"}
    assert rpc(provider(), "preview", args)["error"]["code"] == -32001
    account = link_account(actor=owner, provider="gway-remote", subject=PRINCIPAL)
    assert rpc(provider(None), "preview", args)["error"]["code"] == -32001
    assert rpc(provider("b"*24), "preview", args)["error"]["code"] == -32001
    read = provider(scope="read")
    preview = call(read, "preview", args)
    command = {**args, "expected_context_digest": preview["context_digest"],
               "expected_sequence": 0, "command_id": str(uuid4()), "ttl_seconds": 600}
    assert rpc(read, "prepare", command)["error"]["code"] == -32001
    write = provider()
    assert rpc(write, "prepare", {**command, "principal": PRINCIPAL})["error"]["code"] == -32602
    assert DriveAttempt.objects.count() == 0
    first = call(write, "prepare", command)
    assert call(write, "prepare", command) == first
    saved = call(write, "checkpoint", {"attempt_id": first["handoff"]["attempt_id"],
                                      "report": checkpoint(ctx, first, started.pk)["report"]})
    assert call(read, "inspect", {"drive_id": first["drive_id"]})["checkpoint"] == saved
    revoke_account(actor=owner, account_id=account.pk, expected_version=1)
    assert rpc(write, "inspect", {"drive_id": first["drive_id"]})["error"]["code"] == -32001
    other = django_user_model.objects.create_superuser(username="successor")
    recover_owner_locally(owner_id=other.pk, expected_epoch=1)
    assert rpc(write, "preview", args)["error"]["code"] == -32001
    assert DriveAttempt.objects.count() == 1


def test_one_time_migration_preserves_drive_receipt_and_scope(setup):
    ctx, started = context(setup, "arthexis")
    owner = ctx["actor"]
    args = {k: v for k, v in ctx.items() if k != "actor"}
    account = link_account(actor=owner, provider="gway-remote", subject=PRINCIPAL)
    old = provider()
    preview = call(old, "preview", args)
    command = {**args, "expected_context_digest": preview["context_digest"],
               "expected_sequence": 0, "command_id": str(uuid4()), "ttl_seconds": 600}
    first = call(old, "prepare", command)
    saved = call(old, "checkpoint", {"attempt_id": first["handoff"]["attempt_id"],
                                     "report": checkpoint(ctx, first, started.pk)["report"]})
    replacement = "b" * 24
    inspect = {"drive_id": first["drive_id"]}
    assert rpc(provider(replacement), "inspect", inspect)["error"]["code"] == -32001
    migrate_gway_operator_association(actor=owner, account_id=account.pk, expected_epoch=account.owner_epoch,
                        expected_version=account.version, replacement_subject=replacement)
    assert rpc(old, "inspect", inspect)["error"]["code"] == -32001
    read = provider(replacement, scope="read")
    assert call(read, "inspect", inspect)["checkpoint"] == saved
    assert rpc(read, "prepare", command)["error"]["code"] == -32001
    assert call(provider(replacement), "inspect", inspect)["checkpoint"] == saved
    assert DriveAttempt.objects.count() == 1


def test_paired_operator_preserves_existing_drive_authority(setup, settings):
    from django.test import Client
    from django.urls import reverse
    from apps.governance import operator_sessions
    from apps.governance.models import GovernanceEvent

    settings.PUBLIC_WEB = True
    ctx, started = context(setup, "arthexis")
    owner = ctx["actor"]
    account = link_account(actor=owner, provider="gway-remote", subject=PRINCIPAL)
    bound = operator_sessions.enroll(account_id=account.pk, expected_epoch=account.owner_epoch,
                                       expected_version=account.version)
    args = {k: v for k, v in ctx.items() if k != "actor"}
    write = provider()
    preview = call(write, "preview", args)
    command = {**args, "expected_context_digest": preview["context_digest"],
               "expected_sequence": 0, "command_id": str(uuid4()), "ttl_seconds": 600}
    handoff = call(write, "prepare", command)
    assert DriveAttempt.objects.get(command_id=command["command_id"]).actor_id == owner.pk
    assert GovernanceEvent.objects.filter(operation="drive.prepare", actor=owner, operator=bound.user,
                                          channel="mcp").exists()
    browser = Client()
    path = reverse("operator-login")
    assert browser.post(path, {"action": "begin"}).status_code == 200
    key = browser.session["operator_pair_key"]
    result = write.handle({"jsonrpc": "2.0", "id": 42, "method": "tools/call",
                           "params": {"name": "arthexis_browser_authenticate",
                                      "arguments": {"challenge_id": key}}})
    assert result["result"]["structuredContent"] == {"approved": True}
    assert browser.post(path, {"action": "finish"}).status_code == 302
    response = browser.get(reverse("admin:demand-drive-inspect", args=(handoff["drive_id"],)))
    assert response.status_code == 200
    drive = response.context["drive"]
    owner_links = [
        reverse("admin:index"),
        reverse("admin:workbench-search"),
        reverse("admin:demand-drive-list"),
        reverse("admin:demand-drive-story", args=[drive.story_id]),
        reverse("admin:workflow-monitor", args=[drive.workflow_id]),
        reverse("admin:demand-drive-operations"),
        reverse("admin:demand_strategicitem_changelist"),
    ]
    human = Client()
    human.force_login(owner)
    owner_page = human.get(reverse("admin:demand-drive-inspect", args=[handoff["drive_id"]]))
    assert owner_page.status_code == 200
    for url in owner_links:
        link = f'href="{url}"'.encode()
        assert link not in response.content
        assert browser.get(url).status_code == 403
        assert link in owner_page.content
    assert b'id="drive-copy"' in response.content and b'id="drive-launch"' in response.content
    products = reverse("admin:workbench-products")
    assert f'href="{products}"'.encode() in response.content
    catalog = browser.get(products)
    assert catalog.status_code == 200
    assert b'wb-search-shortcut' not in catalog.content
    assert b'id="nav-filter"' not in catalog.content
    assert b'id="logout-form"' in response.content
    call(write, "checkpoint", {"attempt_id": handoff["handoff"]["attempt_id"],
                               "report": checkpoint(ctx, handoff, started.pk)["report"]})
    recorded = browser.get(reverse("admin:demand-drive-inspect", args=[handoff["drive_id"]]))
    assert recorded.status_code == 200
    assert b"Checkpoint history" in recorded.content
    assert b"Ask the owner to review" in recorded.content
    assert b'id="drive-launch"' not in recorded.content
    for url in owner_links:
        assert f'href="{url}"'.encode() not in recorded.content
    for operation in ("drive.inspect", "drive.history", "drive.context"):
        assert GovernanceEvent.objects.filter(operation=operation, actor=owner, operator=bound.user,
                                              channel="browser").exists()
