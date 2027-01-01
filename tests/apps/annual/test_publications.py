"""Exercise the public wire contract with disposable identities."""
from uuid import uuid4

import pytest

from apps.annual.models import Edition, EditorialReceipt
from apps.annual.publications import PublicationProvider
from apps.governance import operator_sessions
from apps.governance.services import bootstrap_owner, link_account


@pytest.mark.django_db
def test_publication_wire(django_user_model):
    principal = "a" * 24
    owner = django_user_model.objects.create_superuser(username="author")
    state = bootstrap_owner(actor=owner)
    account = link_account(actor=owner, provider="gway-remote", subject=principal)
    binding = operator_sessions.enroll(account_id=account.pk, expected_epoch=state.epoch,
                                       expected_version=account.version)
    provider = PublicationProvider(principal, "execute")

    def rpc(method, **params):
        return provider.handle(dict(jsonrpc="2.0", id=1, method=method, params=params))

    rpc("initialize")
    prefix = "arthexis_drive_annual_"
    assert {tool["name"] for tool in rpc("tools/list")["result"]["tools"]} == {
        prefix + name for name in ("index", "read", "draft", "publish", "bitacora_read", "bitacora_edit")}
    assert "error" in rpc("tools/call", name="arthexis_drive_inspect", arguments={})
    day = "1967-08-03"
    Edition.objects.create(day=day)
    args = dict(command_id=str(uuid4()), day=day, article=None, expected=0,
                copy=dict(title="Nota", body="Laboratorio", place="Lugar", category="Prueba",
                          provenance="Sintética", sources=["https://example.org/a"]))

    def draft():
        return rpc("tools/call", name=prefix + "draft", arguments=args)

    first = draft()
    assert "result" in first and first == draft()
    assert EditorialReceipt.objects.count() == 1
    account.version += 1
    account.save()
    assert "error" in draft()
