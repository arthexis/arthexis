import pytest
from django.test import override_settings

from apps.governance.services import link_account, revoke_account
from tests.apps.integrations.test_drive_fixture import call, rpc
from tests.apps.integrations.test_drive_provider import PRINCIPAL, provider
from tests.apps.workflows.test_services import setup

pytestmark = pytest.mark.django_db


@override_settings(ANNUAL_MCP_ENABLED=True, PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_owner_timeline(setup, client, admin_user):
    from django.core.management import call_command
    call_command("seed_annual")
    actor = setup[0]
    account = link_account(actor=actor, provider="gway-remote", subject=PRINCIPAL)
    owner = provider()
    date = {"day": "1967-04-29"}
    record = call(owner, "annual_index", date)["articles"][1]
    read = {"article": record["article"], "version": 1}
    original = call(owner, "annual_read", read)
    assert "Metro" in original["title"]
    assert original["kind"] == record["kind"] == "historical"
    name = {"name": "Taller de prueba"}
    assert rpc(provider(scope="read"), "annual_campaign", name)["error"]["code"] == -32001
    assert rpc(provider("b"*24), "annual_index", date)["error"]["code"] == -32001
    campaign = call(owner, "annual_campaign", name)["campaign"]
    data = {**date, "article": None, "expected": 0, "campaign": campaign,
            "original_revision": original["revision"],
            "copy": {"title": "Un plano para la estación", "body": "Se anuncia un concurso.",
                     "place": "Ciudad de México", "category": "Ciudad", "sources": [],
                     "provenance": "Ejemplo ficticio"}}
    for bad in ({"day": "1967-02-29"}, {"campaign": None}, {"principal": "bad"},
                {"copy": {**data["copy"], "sources": ["javascript:alert(1)"]}}):
        assert rpc(owner, "annual_draft", {**data, **bad})["error"]["code"] == -32602
    bad = {**data, "copy": {**data["copy"], "title": "[[sin cierre"}}
    assert rpc(owner, "annual_draft", bad)["error"]["code"] == -32602
    data["copy"]["body"] = "Se anuncia [[BORRADOR-PRIVADO|un concurso]]."
    variant = call(owner, "annual_draft", data)
    assert variant["kind"] == "alternative"
    article = variant["article"]
    path = f"/1967/mesa/{campaign}"
    assert client.get(path).status_code == 404
    client.force_login(admin_user)
    assert client.get(path).status_code == 404
    client.force_login(actor)
    assert b"Un plano" not in client.get(path).content
    review = {"article": article, "expected": 1, "review": "Ejemplo revisado",
              "destination": "private"}
    assert rpc(owner, "annual_publish", {**review, "destination": "historical"})["error"]["code"] == -32602
    call(owner, "annual_publish", review)
    page = client.get(path)
    assert "no-store" in page["Cache-Control"]
    assert b"Un plano" in page.content
    stories = page.context["edition"]["days"]["04-29"]
    assert original["title"] not in [x["title"] for x in stories]
    assert stories[1]["basis"] == 1
    assert stories[1]["kind"] == "alternative"
    assert stories[1]["body"][1]["text"] == "un concurso"
    assert b"BORRADOR-PRIVADO" not in page.content
    assert call(owner, "annual_read", {"article": article, "version": 1})["body"] == data["copy"]["body"]
    assert stories[1]["refs"] == original["sources"]
    data["copy"]["body"] = "[[literal|sin intervenir]]"
    second = call(owner, "annual_campaign", {"name": "Segunda"})["campaign"]
    addition = call(owner, "annual_draft", {**data, "campaign": second,
                                             "original_revision": None})
    call(owner, "annual_publish", {**review, "article": addition["article"]})
    alternate = client.get(f"/1967/mesa/{second}").context["edition"]["days"]["04-29"]
    assert len(alternate) == len(stories) + 1
    assert alternate[1]["title"] == original["title"]
    assert alternate[-1]["kind"] == "fiction"
    assert alternate[-1]["body"] == "[[literal|sin intervenir]]"
    assert b"Un plano" not in client.get("/1967?campaign=1").content
    assert call(owner, "annual_read", read) == original
    change = {**data, "article": article, "expected": 1}
    call(owner, "annual_draft", change)
    assert rpc(owner, "annual_draft", change)["error"]["code"] == -32002
    historical = {**change, "article": record["article"], "campaign": None,
                  "original_revision": None}
    assert rpc(owner, "annual_draft", historical)["error"]["code"] == -32602
    historical["copy"] = {**data["copy"], "title": "Corrección", "sources": original["sources"]}
    call(owner, "annual_draft", historical)
    assert client.get("/1967").context["edition"]["days"]["04-29"][1]["title"] == original["title"]
    call(owner, "annual_publish", {**review, "article": record["article"],
                                   "expected": 2, "destination": "historical"})
    assert call(owner, "annual_read", read) == original
    assert client.get("/1967").context["edition"]["days"]["04-29"][1]["title"] == "Corrección"
    revoke_account(actor=actor, account_id=account.pk, expected_version=1)
    assert rpc(owner, "annual_index", date)["error"]["code"] == -32001


def test_default_provider_neither_lists_nor_dispatches_editor(setup):
    from apps.integrations.drive_provider import declarations

    link_account(actor=setup[0], provider="gway-remote", subject=PRINCIPAL)
    assert not any("drive_annual_" in op["name"] for op in declarations())
    owner = provider()
    for name in ("campaign", "index", "read", "draft", "publish"):
        assert rpc(owner, "annual_" + name, {})["error"]["code"] == -32602
    assert rpc(owner, "annual_campaign", {"name": "Blocked"})["error"]["code"] == -32602


@override_settings(ANNUAL_MCP_ENABLED=True)
def test_shared_reading_log(setup, client):
    from django.core.management import call_command

    call_command("seed_annual")
    link_account(actor=setup[0], provider="gway-remote", subject=PRINCIPAL)
    owner = provider()
    day = {"day": "1967-01-03"}
    density = call(owner, "annual_density", day)
    assert (density["noticias"], density["dof"], density["otras"]) == (2, 1, 1)
    assert call(owner, "annual_progress", day)["version"] == 0
    update = dict(day, expected=0, status="expand", notes="Revisar fuente")
    assert rpc(provider(scope="read"), "annual_mark_day", update)["error"]["code"] == -32001
    assert call(owner, "annual_mark_day", update)["version"] == 1
    assert rpc(owner, "annual_mark_day", update)["error"]["code"] == -32002
    client.force_login(setup[0])
    page = "/workbench/annual/edition/1967-01-03/edit/"
    assert b"Revisar fuente" in client.get(page).content
    assert client.post(page, dict(expected=1, status="reviewed", notes="Hecho")).status_code == 302
    assert call(owner, "annual_progress", day)["notes"] == "Hecho"
    assert call(owner, "annual_density", day) == density
    with override_settings(ANNUAL_MCP_ENABLED=False):
        assert "error" in rpc(owner, "annual_progress", day)
