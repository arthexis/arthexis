"""Reader paths and editorial chronology, independent of installation time."""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.urls import resolve, reverse

from apps.annual import editor
from apps.annual.archive import BATCHES, ORIGINAL, SELECTION
from apps.annual.feed import edition
from apps.annual.models import Revision
from apps.annual.updates import updates

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def public(settings):
    settings.PUBLIC_WEB = True
    settings.ALLOWED_HOSTS = ["testserver"]


def test_dated_paths(client):
    for offset in range(365):
        day = date(1967, 1, 1) + timedelta(days=offset)
        url = reverse("annual-day", args=day.strftime("%m %d").split())
        assert url == day.strftime("/1967/%m/%d")
        assert resolve(url).url_name == "annual-day"
    for path in ("00/01", "02/29", "04/31", "1/02", "13/01", "02/29/atlas", "12/00"):
        assert client.get("/1967/" + path).status_code == 404
    for path in ("01/01", "12/31", "07/01"):
        response = client.get("/1967/" + path)
        assert response.status_code == 200
        assert response.context["canonical"] == "/1967/" + path
        assert response.content.index(b'id="atlas-link"') < response.content.index(b'/1967/actualizaciones')
    assert client.get("/1967/12/31/atlas").context["return_path"] == "/1967/12/31"
    assert client.get("/1967?fecha=12-27&x=a&x=b&drift=1").url == "/1967/12/27?x=a&x=b&drift=1"
    assert client.get("/1967/01/02?fecha=03-04").url == "/1967/01/02"
    assert client.get("/1967?fecha=02-29").status_code == 200
    assert client.post("/1967/01/02").status_code == 405


def test_updates_match_archive_and_all_reader_targets(client):
    url = reverse("annual-updates")
    assert client.post(url).status_code == 405
    for page in ("0", "-1", "33", "abc", "999999999999"):
        assert client.get(url, {"page": page}).status_code == 404
    fallback = updates()
    assert len(fallback) == len({item.fragment for item in fallback}) == 784
    assert sum(item.updated == ORIGINAL for item in fallback) == 463
    assert sum(item.updated == SELECTION for item in fallback) == 34 - 7
    assert fallback[0].updated == datetime.fromisoformat(BATCHES[-1][1])
    call_command("seed_annual")
    assert updates() == fallback
    call_command("seed_annual")
    assert updates() == fallback
    anchors = {}
    data = edition(anchors=anchors)
    targets = {fragment: (key, article["title"]) for key, stories in data["days"].items()
               for fragment, article in zip(anchors[key], stories, strict=True)}
    assert targets == {item.fragment: (item.day.strftime("%m-%d"), item.title) for item in fallback}
    for page in (1, 2, 32):
        response = client.get(url, {"page": page})
        assert list(response.context["page"]) == fallback[(page-1)*25:page*25]


def test_only_editorial_changes_reorder_public_articles(client, admin_user, monkeypatch):
    call_command("seed_annual")
    state = SimpleNamespace(owner=admin_user, epoch=1)
    clock = datetime(2031, 2, 1, tzinfo=timezone.utc)
    monkeypatch.setattr("django.utils.timezone.now", lambda: clock)
    copy = dict(title="Alta", body="Texto", provenance="Archivo", category="Noticias",
                place="México", sources=["https://example.org/"])
    before = updates()
    day = "1967-01-01"
    pk = editor.draft(state, None, 0, day, None, None, copy)["article"]
    assert updates() == before
    editor.publish(state, pk, 1, "historical", "ok")
    published = updates()
    assert published[0].updated == clock and published[1:] == before
    clock += timedelta(days=1)
    editor.draft(state, pk, 1, day, None, None, copy)
    editor.publish(state, pk, 2, "historical", "noop")
    assert updates() == published
    editor.draft(state, pk, 2, day, None, None, dict(copy, title="Cambio"))
    campaign = editor.campaign(state, "Privada")["campaign"]
    original = Revision.objects.get(article_id=pk, number=2)
    for basis in (None, original.pk):
        private = editor.draft(state, None, 0, day, campaign, basis,
                               dict(copy, title="Reservado", body="[[Texto|Otro]]" if basis else "Otro"))
        editor.publish(state, private["article"], 1, "private", "ok")
    assert updates() == published
    html = client.get(reverse("annual-updates"), {"drift": "1"}).content
    assert b"Reservado" not in html and b"Cambio" not in html
    editor.publish(state, pk, 3, "historical", "ok")
    call_command("seed_annual")
    current = updates()
    assert current[1:] == before
    assert current[0].fragment == published[0].fragment
    assert current[0].updated == clock and current[0].title == "Cambio"
