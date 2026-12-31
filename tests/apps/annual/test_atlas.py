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
    assert len(RESOURCES) == len({entry.slug for entry in RESOURCES}) == 61
    assert {r.slug for r in RESOURCES if not r.online} == {
        "habana", "orleans", "plan-piloto", "comandancia", "cabildo", "vizcaya", "saens",
        "fraccionamientos", "mercado-juarez",
        "catalogo-jauregui", "estacion-golfo", "hojas-icgc", "southwesterner",
    }
    assert len({entry.url for entry in RESOURCES}) == 61
    assert sum(entry.online for entry in RESOURCES) == 48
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
        for label, url in entry.supplements:
            parsed = urlsplit(url)
            assert entry.online and label and parsed.scheme == "https" and parsed.hostname and not parsed.username
            assert f'href="{escape(url)}" rel="noreferrer">{escape(label)} ↗</a>' in card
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
    assert len(CONTEXT) == 21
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
                assert target == f"/1967/{key[:2]}/{key[3:]}/atlas#{resource.slug}"
            else:
                assert urlsplit(target).scheme == "https"
    assert links["12-30"]["Pésame a Canadá"]["Vincent Massey"].startswith("https://www.gg.ca/")
    monkeypatch.setitem(PEOPLE, "Vincent Massey", "javascript:alert(1)")
    assert not contextual_links()["12-30"]["Pésame a Canadá"]
    monkeypatch.setitem(SITES, "Estadio Universitario", "olimpico")
    assert not any(contextual_links()["07-13"].values())


def test_third_atlas_selection_preserves_historical_scope():
    additions = {r.slug: r for r in RESOURCES[24:31]}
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


def test_fourth_atlas_selection_keeps_dates_and_sources_separate():
    additions = {r.slug: r for r in RESOURCES[31:38]}
    assert set(additions) == {
        "fraccionamientos", "ferrocarril-indice", "mercado-juarez", "brownsville",
        "biblioteca-marti", "metro-obras", "finca-vigia",
    }
    assert not set(additions).intersection(SITES.values())
    assert not any(item.known for item in additions.values())
    urls = [entry.url for entry in RESOURCES[:38]]
    urls.extend(url for entry in RESOURCES[:38] for _, url in entry.supplements)
    assert len(set(urls)) == len(urls) == 40
    assert "2020" in additions["fraccionamientos"].note
    assert "sin localizar" in additions["ferrocarril-indice"].place
    assert "1909" in additions["mercado-juarez"].note
    border = additions["brownsville"]
    assert "1956 impresa en 1959" in border.source and border.url.endswith("metapth457439/")
    ((east, url),) = border.supplements
    assert "1955 impresa en 1961" in east and url.endswith("metapth446655/")
    library = additions["biblioteca-marti"]
    assert library.year == "1958" and "1957" in library.issued
    assert additions["metro-obras"].status == "En construcción"
    assert "21 de julio de 1962" in additions["finca-vigia"].note


def test_fifth_atlas_selection_distinguishes_reference_and_issue_dates():
    additions = {r.slug: r for r in RESOURCES[38:45]}
    assert set(additions) == {
        "catalogo-jauregui", "estacion-golfo", "carso-cuba", "hojas-icgc",
        "san-antonio-east", "san-luis-pass", "galveston-puerto",
    }
    assert not set(additions).intersection(SITES.values())
    assert not any(item.known for item in additions.values())
    assert "CC BY-NC-SA 4.0" in additions["catalogo-jauregui"].rights
    station = additions["estacion-golfo"]
    assert "7 de junio de 1967" in station.note and "1970" in station.issued
    assert additions["carso-cuba"].year == "1968"
    assert "29, 36, 47, 55 y 59" in additions["hojas-icgc"].note
    east = additions["san-antonio-east"]
    assert east.year == "1967" and "1969" in east.issued
    coast = additions["san-luis-pass"]
    assert coast.year == "1942–1943" and coast.issued == "1955"
    port = additions["galveston-puerto"]
    assert "1971" in port.issued and port.supplements[0][1].endswith("#page=37")
    urls = [entry.url for entry in RESOURCES[:45]]
    urls.extend(url for entry in RESOURCES[:45] for _, url in entry.supplements)
    assert len(set(urls)) == len(urls) == 48
    assert len([item for item in RESOURCES[:45] if not item.online]) == 12


def test_sixth_atlas_selection_keeps_the_boundary_document_separate_from_the_map():
    additions = {r.slug: r for r in RESOURCES[45:50]}
    assert set(additions) == {"el-paso", "chamizal", "southwesterner", "aula-magna", "longhorn-cavern"}
    assert set(additions).intersection(SITES.values()) == {"chamizal"}
    assert {r.slug: r.known for r in additions.values() if r.known} == {"chamizal": "1967-10-28"}
    assert contextual_links()["10-28"]["La frontera celebra el acuerdo"] == {
        "El Chamizal": "/1967/10/28/atlas#chamizal",
    }
    chart = additions["el-paso"]
    assert chart.year == "1955" and "1967" in chart.issued
    assert "sin portada" in chart.supplements[0][0]
    assert not additions["southwesterner"].online
    assert "2019" in additions["aula-magna"].issued
    assert additions["longhorn-cavern"].year == "1966–1967"
    urls = [r.url for r in RESOURCES[:50]]
    urls.extend(url for r in RESOURCES[:50] for _, url in r.supplements)
    assert len(set(urls)) == len(urls) == 54
    assert sum(r.online + len(r.supplements) for r in RESOURCES[:50]) == 41


def test_seventh_atlas_selection_distinguishes_original_dates_and_later_editions():
    additions = {r.slug: r for r in RESOURCES[50:56]}
    assert set(additions) == {
        "teatro-republica", "houston-golfo", "orleans-ball-room",
        "arte-colonial", "historico-26-julio", "van-raub-elmendorf",
    }
    assert not set(additions).intersection(SITES.values())
    assert not any(r.known for r in additions.values())
    assert additions["teatro-republica"].year == "1957–1958"
    assert additions["orleans-ball-room"].year == "1963"
    assert "10 de octubre de 1967" in additions["arte-colonial"].note
    assert "25 de julio de 1967" in additions["historico-26-julio"].note
    houston = additions["houston-golfo"]
    assert houston.year == "1956" and "1963" in houston.issued
    pair = additions["van-raub-elmendorf"]
    assert pair.year == "1967" and "1973" in pair.note and "1975" in pair.issued
    assert pair.url.endswith("metapth451418/")
    assert pair.supplements[0][1].endswith("metapth446514/")
    urls = [r.url for r in RESOURCES]
    urls.extend(url for r in RESOURCES for _, url in r.supplements)
    assert len(set(urls)) == len(urls) == 69
    assert sum(r.online + len(r.supplements) for r in RESOURCES) == 56


def test_tlatelolco_records_separate_event_and_distribution():
    from apps.annual import tlatelolco

    records = {entry.slug: entry for entry in RESOURCES[56:]}
    assert records["copredal-acuerdo"].url == tlatelolco.SPEECH_12
    assert records["copredal-clausura"].url == tlatelolco.SPEECH_14
    assert "28 de febrero" in records["copredal-actas"].issued
    treaty = records["tratado-tlatelolco"]
    assert treaty.year == "14 de febrero de 1967" and "26 de abril de 1968" in treaty.issued
    assert treaty.url == tlatelolco.TREATY
    assert records["fondo-garcia-robles"].year == "1930–1992"
