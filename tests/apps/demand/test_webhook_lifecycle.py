import json
from io import StringIO
from uuid import UUID, uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.core.management import call_command, CommandError

from apps.configuration.codec import ConfigurationError
from apps.demand import webhook_lifecycle as lifecycle, github_work
from apps.demand.models import GitHubWebhookEnrollment, GitHubWebhookLifecycle, GitHubRefreshHint, Repository
from apps.governance.services import bootstrap_owner, link_account, recover_owner_locally
from apps.integrations.drive_provider import invoke, declarations

pytestmark = pytest.mark.django_db
NAME = "arthexis/disposable"
PRINCIPAL = "a"*24

@pytest.fixture
def owner_repo(django_user_model):
    owner = django_user_model.objects.create_superuser(username="owner")
    bootstrap_owner(actor=owner)
    link_account(actor=owner, provider="gway-remote", subject=PRINCIPAL)
    repo = Repository.objects.create(provider=github_work.PROVIDER, external_id=101, name=NAME,
        enabled=False, status="inventory-only")
    return owner, repo

def tool(action, scope="execute", **arguments):
    return invoke(principal=PRINCIPAL, scope=scope, name="arthexis_webhook_"+action, arguments=arguments)

def finish(owner, receipt, code, hook_id=None):
    return lifecycle.finish(actor=owner, epoch=1, command_id=UUID(receipt["command_id"]), code=code, hook_id=hook_id)

def test_contract_cli_and_owner(owner_repo, django_user_model):
    owner, repo = owner_repo
    tools = [t for t in declarations() if t["name"].startswith("arthexis_webhook_")]
    assert len(tools)==3
    for t in tools:
        assert set(t["inputSchema"]["properties"]) == {"repository"}
        assert t["inputSchema"]["additionalProperties"] is False
    assert tool("status", "read", repository=NAME)["state"] == "unknown"
    with pytest.raises(PermissionDenied):
        tool("enable", "read", repository=NAME)
    with pytest.raises(ConfigurationError):
        tool("enable", repository=NAME, secret="fixture-only")
    other = django_user_model.objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        lifecycle.enable(actor=other, repository=NAME)
    first = tool("enable", repository=NAME)
    out = StringIO()
    call_command("webhook", "enable", NAME, stdout=out)
    assert json.loads(out.getvalue()) == first == tool("enable", repository=NAME)
    assert GitHubWebhookLifecycle.objects.count()==1
    assert not GitHubWebhookEnrollment.objects.exists()
    with pytest.raises(ConfigurationError):
        tool("disable", repository=NAME)
    final = finish(owner, first, "absent")
    assert final["state"] == "blocked" and final["code"] == "secret_provider_unapproved"
    assert final["delivery_verified"] is False
    assert tool("status", "read", repository=NAME) == final
    assert not GitHubWebhookEnrollment.objects.exists()

def test_revoke_only_when_absent_and_preserve_receipts(owner_repo):
    owner, repo = owner_repo
    enrollment = GitHubWebhookEnrollment.objects.create(repository=repo, owner_epoch=1)
    hint = GitHubRefreshHint.objects.create(enrollment=enrollment, delivery_id=uuid4(),
        kind="issue", external_id=501, number=1)
    first = tool("disable", repository=NAME)
    result = finish(owner, first, "unmanaged", 123)
    assert result["state"]=="blocked" and result["enrolled"]
    second = tool("disable", repository=NAME)
    result = finish(owner, second, "absent")
    assert result["state"]=="disabled" and not result["enrolled"]
    hint.refresh_from_db()
    assert hint.processed_at is None
    assert GitHubWebhookLifecycle.objects.count()==2
    assert GitHubRefreshHint.objects.count()==1

def test_epoch_and_identity_fences(owner_repo, django_user_model):
    owner, repo = owner_repo
    with pytest.raises(ConfigurationError):
        tool("enable", repository="other/disposable")
    first = tool("enable", repository=NAME)
    successor = django_user_model.objects.create_superuser(username="successor")
    recover_owner_locally(owner_id=successor.pk, expected_epoch=1)
    with pytest.raises(PermissionDenied):
        tool("status", repository=NAME)
    with pytest.raises(PermissionDenied):
        finish(owner, first, "absent")
    assert lifecycle.pending(2) == []
    assert lifecycle.status(actor=successor, repository=NAME)["state"] == "unknown"
    repo.status = "retired"
    repo.save(update_fields=["status"])
    with pytest.raises(ConfigurationError):
        lifecycle.enable(actor=successor, repository=NAME)

def test_internal_collector_requires_epoch(owner_repo, monkeypatch):
    owner, repo = owner_repo
    first = tool("enable", repository=NAME)
    out = StringIO()
    flags = {"owner_id": owner.pk, "owner_epoch": 1, "confirm_local_operator": True}
    call_command("repository_webhook_collect", "pending", stdout=out, **flags)
    assert json.loads(out.getvalue())[0]["command_id"] == first["command_id"]
    with pytest.raises(CommandError):
        call_command("repository_webhook_collect", "pending", **{**flags,"owner_epoch":2})
    monkeypatch.setattr("sys.stdin", StringIO(json.dumps({"command_id":first["command_id"],
        "code":"absent","hook_id":None})))
    call_command("repository_webhook_collect", "finish", stdout=StringIO(), **flags)
    assert tool("status", repository=NAME)["code"]=="secret_provider_unapproved"

def test_renamed_identity_fences_old_command(owner_repo):
    owner, repo = owner_repo
    first = tool("enable", repository=NAME)
    repo.name = "arthexis/renamed"
    repo.save(update_fields=["name"])
    assert lifecycle.pending(1) == []
    assert lifecycle.status(actor=owner, repository=repo.name)["state"] == "unknown"
    with pytest.raises(ConfigurationError):
        finish(owner, first, "absent")
    second = lifecycle.enable(actor=owner, repository=repo.name)
    assert second["command_id"] != first["command_id"]
    assert GitHubWebhookLifecycle.objects.get(command_id=first["command_id"]).code == "identity_changed"
