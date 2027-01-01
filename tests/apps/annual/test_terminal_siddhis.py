import json

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import Client, override_settings
from django.urls import reverse

from apps.annual.models import Bitacora, TerminalAbility, TerminalDossier


@pytest.fixture
def readers():
    cache.clear()
    User = get_user_model()
    return User.objects.create_user(username="reader", password="temporary-fixture-password")


@pytest.fixture
def dossiers():
    known = []
    for slug, public, published in (("fixture-a", True, True), ("fixture-b", True, True),
                                     ("fixture-draft", True, False), ("fixture-hidden", False, True)):
        person = Bitacora.objects.create(slug=slug, name=f"Persona {slug}", summary="Hecho histórico", published=public)
        dossier = TerminalDossier.objects.create(bitacora=person, published=published, restriction=f"Secreto {slug}")
        TerminalAbility.objects.create(dossier=dossier, name=f"Habilidad {slug}", description=f"Descripción {slug}",
                                       siddhi="prapti", level=2)
        known.append((person, dossier))
    return known


@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_terminal_is_auth_only_and_no_history_leak(client, readers, dossiers):
    path = reverse("annual-bitacora", args=("fixture-a",))
    lib = reverse("terminal-siddhi", args=("prapti",))
    guest = client.get(path)
    assert guest.status_code == 200
    assert "Hecho histórico" in guest.content.decode()
    assert "Acceso a Terminal" in guest.content.decode()
    assert "Secreto" not in guest.content.decode() and "Habilidad fixture" not in guest.content.decode()
    assert client.get(lib).status_code == 404
    assert client.get(reverse("terminal-siddhis")).status_code == 404
    client.force_login(readers)
    page = client.get(path)
    text = page.content.decode()
    assert "Habilidad fixture-a" in text and "Secreto fixture-a" in text
    assert f'{lib}#nivel-2' in text and "Expediente de ficción" in text
    for body in (text, client.get(reverse("annual-bitacoras")).content.decode()):
        assert "Biblioteca de Siddhis" not in body and "Cerrar sesión" not in body
        assert "Manejar Suscripción" not in body and 'class="terminal-nav"' not in body
    assert "Las cronologías son retrospectivas" not in text
    assert "no-store" in page.headers["Cache-Control"] and "Cookie" in page.headers["Vary"]
    assert page.headers["X-Robots-Tag"] == "noindex, nofollow"
    library = client.get(lib)
    body = library.content.decode()
    assert "Habilidad fixture-a" in body and "Habilidad fixture-b" in body
    assert "fixture-draft" not in body and "fixture-hidden" not in body
    assert all(f'id="nivel-{n}"' in body for n in range(1, 6))
    assert "no-store" in library.headers["Cache-Control"]
    assert client.get(reverse("terminal-siddhi", args=("invalid",))).status_code == 404
    assert client.get(reverse("annual-bitacora", args=("fixture-draft",))).content.decode().find("Secreto") < 0
    assert client.get(reverse("annual-bitacora", args=("fixture-hidden",))).status_code == 404
    assert client.get("/workbench/").status_code in (302, 403, 404)
    assert client.get(reverse("terminal-logout")).status_code == 405
    client.post(reverse("terminal-logout"))
    assert "Secreto" not in client.get(path).content.decode()


@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_login_uses_session_csrf_and_safe_next(readers, dossiers):
    login = reverse("terminal-login")
    client = Client(enforce_csrf_checks=True)
    assert client.get(login).status_code == 200
    data = {"username": readers.username, "password": "temporary-fixture-password",
            "next": "https://example.invalid/"}
    assert client.post(login, data).status_code == 403
    data["csrfmiddlewaretoken"] = client.cookies["csrftoken"].value
    response = client.post(login, data)
    assert response.status_code == 302 and response.url == reverse("terminal-profile")
    assert client.get(reverse("terminal-siddhi", args=("prapti",))).status_code == 200
    assert client.post(reverse("terminal-logout")).status_code == 403
    assert client.post(reverse("terminal-logout"), {"csrfmiddlewaretoken": client.cookies["csrftoken"].value}).status_code == 302
    assert client.get(reverse("terminal-siddhis")).status_code == 404


@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_terminal_uses_shared_login_budget_and_inactive_account(client, readers):
    from arthexis.password_recovery import within_budget
    for _ in range(10):
        assert within_budget("127.0.0.1", scope="login", limit=10, total=120)
    login = reverse("terminal-login")
    assert client.post(login, {"username": readers.username, "password": "temporary-fixture-password"}).status_code == 429
    assert client.get(reverse("terminal-siddhis")).status_code == 404
    cache.clear()
    readers.is_active = False
    readers.save()
    response = client.post(login, {"username": readers.username, "password": "temporary-fixture-password"})
    assert response.status_code == 200
    assert client.get(reverse("terminal-siddhis")).status_code == 404


@pytest.mark.django_db
def test_private_import_is_preview_first_idempotent_and_atomic(tmp_path):
    for slug in ("one", "two"):
        Bitacora.objects.create(slug=slug, name=slug, summary="Hechos", published=True)
    data = {"version": 1, "dossiers": [{"bitacora": "one", "restriction": "Límite privado",
             "abilities": [{"name": "Nombre privado", "description": "Manifestación", "siddhi": "anima", "level": 1}]}]}
    path = tmp_path / "fixture.json"
    path.write_text(json.dumps(data))
    call_command("load_terminal_dossiers", str(path))
    assert TerminalDossier.objects.count() == 0
    call_command("load_terminal_dossiers", str(path), "--apply")
    assert TerminalDossier.objects.count() == 1 and not TerminalDossier.objects.get().published
    call_command("load_terminal_dossiers", str(path), "--apply", "--publish")
    assert TerminalDossier.objects.get().published
    assert TerminalAbility.objects.count() == 1
    call_command("load_terminal_dossiers", str(path), "--apply", "--publish")
    assert TerminalAbility.objects.count() == 1
    data["dossiers"][0]["restriction"] = "Cambio no autorizado"
    path.write_text(json.dumps(data))
    with pytest.raises(CommandError, match="no se sobreescribirá"):
        call_command("load_terminal_dossiers", str(path), "--apply")
    assert TerminalDossier.objects.get().restriction == "Límite privado"
    data["dossiers"][0]["bitacora"] = "two"
    data["dossiers"].append({"bitacora": "missing", "restriction": "Otro", "abilities": []})
    path.write_text(json.dumps(data))
    with pytest.raises(CommandError):
        call_command("load_terminal_dossiers", str(path), "--apply")
    assert TerminalDossier.objects.count() == 1
    ability = TerminalAbility.objects.get()
    with pytest.raises(IntegrityError), transaction.atomic():
        TerminalAbility.objects.filter(pk=ability.pk).update(level=6)


@pytest.mark.django_db
def test_local_terminal_reader_provisioning_never_elevates_or_replaces(monkeypatch):
    from apps.annual.management.commands import create_terminal_reader

    inputs = iter(["a-very-long-fixture-password", "a-very-long-fixture-password"])
    monkeypatch.setattr(create_terminal_reader.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(create_terminal_reader, "getpass", lambda _: next(inputs))
    call_command("create_terminal_reader", "fiction-reader")
    User = get_user_model()
    reader = User.objects.get(username="fiction-reader")
    assert reader.is_active and not reader.is_staff and not reader.is_superuser
    assert reader.check_password("a-very-long-fixture-password")
    with pytest.raises(CommandError, match="ya existe"):
        call_command("create_terminal_reader", "Fiction-Reader")
    assert User.objects.filter(username__iexact="fiction-reader").count() == 1

@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_subscribers_page_has_disabled_signup_and_no_private_data(client, readers, dossiers):
    for url in (reverse("annual-1967"), reverse("annual-day", args=("03", "28"))):
        paper = client.get(url).content.decode()
        assert '<a id="share">Enlace de esta edición</a>' in paper
        assert '<a id="subscribers" href="/1967/terminal/acceso">Nuestros suscriptores</a>' in paper
        assert paper.index('id="share"') < paper.index('id="subscribers"')
    page = client.get(reverse("terminal-login"))
    body = page.content.decode()
    assert page.status_code == 200
    assert "<h2>Nuestros suscriptores</h2>" in body and "Biblioteca de Siddhis" in body
    assert 'type="button" disabled aria-describedby="subscription-note">Solicitar una nueva suscripción*</button>' in body
    assert "activado su Partícula Alexia" in body
    assert "Secreto fixture" not in body and "Habilidad fixture" not in body
    assert 'name="username"' in body and 'name="password"' in body
    client.force_login(readers)
    authenticated = client.get(reverse("terminal-login"))
    assert authenticated.url == reverse("terminal-profile")
    profile = client.get(authenticated.url).content.decode()
    assert "Cerrar sesión" in profile and "Mi bitácora" in profile
    assert f"<h1>{readers.get_username()}</h1>" in profile
    assert "<h2>Manejar Suscripción</h2>" not in profile and "Usuario:" not in profile
    assert 'href="/1967/terminal/perfil">Manejar Suscripción</a>' not in profile
    archive = client.get(reverse("annual-bitacoras")).content.decode()
    assert 'href="/1967/terminal/perfil">Manejar Suscripción</a>' not in archive
    assert 'id="subscribers" href="/1967/terminal/perfil">Manejar Suscripción</a>' in client.get(reverse("annual-1967")).content.decode()
    assert 'class="subscriber-logout" method="post"' in profile
    assert "nav .subscriber-logout{margin-left:auto}" in profile
    assert 'name="password"' not in profile


@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_subscriber_existing_account_profile_and_private_timeline(client, readers):
    from apps.annual.models import SubscriberBitacora, SubscriberEntry
    User = get_user_model()
    existing = User.objects.create_superuser(username="owner-fixture", password="fixture-owner-password")
    profile = reverse("terminal-profile")
    index = reverse("annual-bitacoras")
    assert client.get(profile).url.startswith(reverse("terminal-login"))
    assert client.post(reverse("terminal-login"), {"username": existing.username,
                       "password": "fixture-owner-password"}).url == profile
    for paper in (reverse("annual-1967"), reverse("annual-day", args=("03", "28"))):
        response = client.get(paper)
        assert "Manejar Suscripción" in response.content.decode() and "Nuestros suscriptores" not in response.content.decode()
        assert "Cookie" in response.headers["Vary"] and "no-store" in response.headers["Cache-Control"]
    assert SubscriberBitacora.objects.count() == 0
    assert client.get(profile).status_code == 200
    assert SubscriberBitacora.objects.count() == 0
    assert client.post(profile, {"name": "Perfil reservado", "summary": "Resumen reservado", "owner": readers.pk}).url == profile
    log = SubscriberBitacora.objects.get()
    assert log.owner_id == existing.pk
    path = reverse("terminal-subscriber-bitacora", args=(log.slug,))
    assert "Perfil reservado" in client.get(index).content.decode()
    new = reverse("terminal-entry-new")
    payload = {"title": "Evento reservado", "summary": "Texto reservado", "start": "1967-01-01",
               "end": "1967-01-01", "precision": "day", "place": "Ciudad", "source_url": "https://example.org/",
               "evidence": "Prueba", "context": "", "revisions": ""}
    assert client.post(new, payload).url == profile
    entry = SubscriberEntry.objects.get()
    edit = reverse("terminal-entry-edit", args=(entry.pk,))
    private = client.get(path).content.decode()
    assert "Evento reservado" in private and "Editar mi bitácora" in private
    assert "Biblioteca de Siddhis" not in private and "Cerrar sesión" not in private
    assert "Manejar Suscripción</a>" not in private
    assert "01/01/1967 · 1967" not in private
    assert "no-store" in client.get(path).headers["Cache-Control"]
    client.force_login(readers)
    assert "Perfil reservado" in client.get(index).content.decode()
    assert "Evento reservado" in client.get(path).content.decode()
    assert client.get(edit).status_code == 404
    assert client.post(edit, {**payload, "title": "Otro"}).status_code == 404
    assert client.post(profile, {"name": "Mi propia bitácora", "summary": "otra", "owner": existing.pk}).url == profile
    assert SubscriberBitacora.objects.get(owner=existing).name == "Perfil reservado"
    assert SubscriberEntry.objects.get().title == "Evento reservado"
    client.post(reverse("terminal-logout"))
    assert client.get(path).status_code == 404
    assert "Perfil reservado" not in client.get(index).content.decode()
    assert "Manejar Suscripción" not in client.get(reverse("annual-1967")).content.decode()
    assert "Nuestros suscriptores" in client.get(reverse("annual-1967")).content.decode()
    assert client.get(edit).status_code == 404
    assert client.post(new, payload).status_code == 404
