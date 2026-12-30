from datetime import date
from urllib.parse import urlsplit

import pytest
from django.test import override_settings
from django.urls import reverse
from django.utils.html import escape

from apps.annual.atlas import CONTEXT, PEOPLE, RESOURCES, SITES, contextual_links
from apps.annual.feed import edition


@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_public_atlas(client):
    path = reverse("annual-atlas")
    assert path == "/1967/atlas"
    page = client.get(path)
    assert page.status_code == 200 and client.post(path).status_code == 405
    assert client.get(path + "?fecha=07-09&campaign=1&drift=1").content == page.content
    assert len(RESOURCES) == len({entry.slug for entry in RESOURCES}) == 31
    assert {r.slug for r in RESOURCES if not r.online} == {
        "habana", "orleans", "plan-piloto", "comandancia", "cabildo", "vizcaya", "saens",
    }
    assert len({entry.url for entry in RESOURCES}) == 31
    assert sum(entry.online for entry in RESOURCES) == 24
    assert b"tile.loc.gov/storage-services/master/pnp/habshaer/tx/tx0200/tx0202" not in page.content
    assert b"HABS TX-3129" in page.content
    assert b"1198264" in page.content and b"G4924.H3 1963 .T8" in page.content
    assert b"digitalcollections.library.tamu.edu/node/5587" not in page.content
    for entry in RESOURCES:
        assert entry.rights and entry.source and entry.place and entry.year
        parsed = urlsplit(entry.url)
        assert parsed.scheme == "https" and parsed.hostname and not parsed.username
        card = page.content.decode().split(f'<article id="{entry.slug}"')[1].split("</article>")[0]
        assert escape(entry.source) in card
        assert (f'href="{escape(entry.url)}"' in card) == entry.online
        assert ("Consulta en archivo" in card) != entry.online
        if not entry.online:
            assert "<a " not in card
        assert f'id="{entry.slug}"'.encode() in page.content
    assert b'context-links' not in page.content
    assert b'<img' not in page.content
    assert b'font-display: swap' in page.content
    paper = client.get('/1967').content.decode()
    assert 'Atlas del Anillo Dorado' in paper
    assert 'referencias biográficas modernas pueden incluir hechos posteriores' in paper
    rights = {r.slug: r.rights for r in RESOURCES}
    assert 'terceros' in rights['le-pretre']
    assert 'Autor de la obra' in rights['plan-piloto']
    assert 'Board of Regents' in rights['republica']


@pytest.mark.django_db
def test_editorial_context_is_explicit_and_dated(monkeypatch):
    days = edition()["days"]
    links = contextual_links()
    assert len(CONTEXT) == 20
    assert "07-09" not in links
    for key, title, names in CONTEXT:
        story, = [r for r in days[key] if r["title"] == title]
        for name in names:
            assert name in story["body"]
            target = links[key][title][name]
            if name in SITES:
                resource, = [r for r in RESOURCES if r.slug == SITES[name]]
                assert resource.status == "Existente"
                assert date.fromisoformat(resource.known) <= date.fromisoformat("1967-" + key)
                assert target == f"/1967/atlas?fecha={key}#{resource.slug}"
            else:
                assert urlsplit(target).scheme == "https"
    assert links["12-30"]["Pésame a Canadá"]["Vincent Massey"].startswith("https://www.gg.ca/")
    monkeypatch.setitem(PEOPLE, "Vincent Massey", "javascript:alert(1)")
    assert not contextual_links()["12-30"]["Pésame a Canadá"]
    monkeypatch.setitem(SITES, "Estadio Universitario", "olimpico")
    assert not any(contextual_links()["07-13"].values())


def test_third_atlas_selection_preserves_historical_scope():
    additions = {r.slug: r for r in RESOURCES[24:]}
    assert set(additions) == {
        "rectoria", "anuario-arquitectura", "saens", "bigfoot",
        "overtown", "poey", "artes-decorativas",
    }
    assert not set(additions).intersection(SITES.values())
    assert all(not item.known for item in additions.values())
    yearbook = additions["anuario-arquitectura"]
    assert yearbook.issued == "1 de junio de 1968" and yearbook.status == "Retrospectiva"
    assert additions["bigfoot"].year == "1964" and "1967" in additions["bigfoot"].issued
    assert additions["overtown"].status == "Retrospectiva"
    assert "Capitolio" in additions["poey"].place
    assert "Obispo" not in additions["poey"].place
    assert not additions["saens"].online
