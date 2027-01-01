from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, override_settings
from django.urls import reverse

from apps.annual import bitacora_editor as editor
from apps.annual.models import Bitacora, BitacoraEditReceipt, BitacoraEntry, Revision, Source
from apps.configuration.codec import ConfigurationError
from apps.governance.services import GovernanceConflict, bootstrap_owner

pytestmark = pytest.mark.django_db

LOG = dict(title="Personaje de prueba", summary="Cronología sintética.", published=False)
ENTRY = dict(title="Publicación de prueba", summary="Resumen propio.", published=False,
             start="1967-01-01", end="1967-12-31", precision="year", place="",
             source="https://example.org/catalogue", evidence="Año registrado en el catálogo.",
             context=False, revisions=[])


@pytest.fixture
def owner():
    user = get_user_model().objects.create_superuser(username="bitacora-owner")
    bootstrap_owner(actor=user)
    return user


def change(owner, entry="", expected="", copy=None, command_id=None):
    return editor.edit(actor=owner, binding=None, command_id=command_id or str(uuid4()),
        bitacora="sample", entry=entry, expected=expected, copy=copy or LOG, review="Cotejo de prueba.")


def test_editor_validation_concurrency_receipt_and_replay(owner, monkeypatch):
    first_id = str(uuid4())
    first = change(owner, command_id=first_id)
    assert first == change(owner, command_id=first_id)
    assert editor.read(actor=owner, bitacora="sample", entry="")["expected"] == first["expected"]
    with pytest.raises(GovernanceConflict):
        change(owner, command_id=first_id, copy={**LOG, "title": "Different"})
    with pytest.raises(GovernanceConflict):
        change(owner, copy={**LOG, "published": True})
    second = change(owner, expected=first["expected"], copy={**LOG, "published": True})
    third = change(owner, expected=second["expected"])
    assert third["expected"] != first["expected"]  # no ABA replay
    assert change(owner, command_id=first_id) == first
    assert BitacoraEditReceipt.objects.count() == 3
    with pytest.raises(ConfigurationError):
        change(owner, "event", copy={**ENTRY, "start": "1967-02-01"})
    with pytest.raises(ConfigurationError):
        change(owner, "event", copy={**ENTRY, "source": "http://example.org"})
    with pytest.raises(ConfigurationError):
        change(owner, "event", copy={**ENTRY, "revisions": [99999]})
    assert not BitacoraEntry.objects.exists() and not Source.objects.exists()
    receipt = change(owner, "event", copy=ENTRY)
    assert receipt["expected"] == editor.read(actor=owner, bitacora="sample", entry="event")["expected"]
    assert BitacoraEntry.objects.get().date_label == "1967"
    assert BitacoraEditReceipt.objects.get(pk=receipt["receipt"]).before is None
    def fail(**kwargs):
        raise GovernanceConflict("Synthetic receipt failure.")
    monkeypatch.setattr(BitacoraEditReceipt.objects, "create", fail)
    with pytest.raises(GovernanceConflict):
        change(owner, "event", expected=receipt["expected"], copy={**ENTRY, "title": "Uncommitted"})
    assert BitacoraEntry.objects.get().title == ENTRY["title"]


@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_workbench_forms_are_owner_only_csrf_and_publish_explicitly(owner):
    client = Client()
    add = reverse("admin:bitacora-add")
    assert client.get(add).status_code == 302
    outsider = get_user_model().objects.create_superuser(username="outsider")
    client.force_login(outsider)
    assert client.get(add).status_code == 403
    client.force_login(owner)
    response = client.get(add)
    assert response.status_code == 200
    assert b"Confirmar cambio editorial" in response.content
    assert "no-store" in response["Cache-Control"]
    data = {**LOG, "slug": "sample", "expected": "", "command_id": str(uuid4()), "review": "Revisado."}
    data.pop("published")
    assert client.post(add, data).status_code == 302
    public = reverse("annual-bitacora", args=("sample",))
    assert client.get(public).status_code == 404
    edit_url = reverse("admin:bitacora-edit", args=("sample",))
    record = editor.read(actor=owner, bitacora="sample", entry="")
    confirm = {**data, "expected": record["expected"], "command_id": str(uuid4()), "published": "on"}
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(owner)
    assert strict.post(edit_url, confirm).status_code == 403
    assert client.post(edit_url, confirm).status_code == 302
    assert client.get(public).status_code == 200
    assert client.get(edit_url).status_code == 200
    new = reverse("admin:bitacora-entry-add", args=("sample",))
    entry = {**ENTRY, "slug": "event", "expected": "", "command_id": str(uuid4()), "review": "Revisado.",
             "revisions": ""}
    entry.pop("published")
    entry.pop("context")
    assert client.post(new, entry).status_code == 302
    assert BitacoraEntry.objects.count() == 1
    assert ENTRY["title"] not in client.get(public).content.decode()
    edit_entry = reverse("admin:bitacora-entry-edit", args=("sample", "event"))
    assert client.get(edit_entry).status_code == 200
    read = editor.read(actor=owner, bitacora="sample", entry="event")
    publish = {**entry, "published": "on", "expected": read["expected"], "command_id": str(uuid4())}
    assert client.post(edit_entry, publish).status_code == 302
    assert ENTRY["title"] in client.get(public).content.decode()
    assert client.post(edit_entry, {**publish, "command_id": str(uuid4())}).status_code == 409
    assert BitacoraEditReceipt.objects.count() == 4


def test_removing_reviewed_link_persists_across_seed(owner):
    call_command("seed_annual")
    call_command("seed_bitacoras")
    record = editor.read(actor=owner, bitacora="pablo-vi", entry="populorum")
    assert record["copy"]["revisions"]
    entry = BitacoraEntry.objects.get(bitacora__slug="pablo-vi", slug="populorum")
    rev = Revision.objects.get(pk=record["copy"]["revisions"][0])
    # Invalid target from an alternate historical revision cannot replace the link.
    with pytest.raises(ConfigurationError):
        editor.edit(actor=owner, binding=None, command_id=str(uuid4()), bitacora="pablo-vi",
            entry="populorum", copy={**record["copy"], "revisions": [rev.pk + 100000]},
            expected=record["expected"], review="Revisión.")
    editor.edit(actor=owner, binding=None, command_id=str(uuid4()), bitacora="pablo-vi",
        entry="populorum", copy={**record["copy"], "revisions": []},
        expected=record["expected"], review="Retirar relación no comprobada.")
    call_command("seed_bitacoras")
    assert not entry.article_links.exists()
