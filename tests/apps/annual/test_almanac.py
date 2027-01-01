import csv
import json
from datetime import date, timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.template.loader import render_to_string

from apps.annual.almanac import almanac
from apps.annual.chronicle import EVENTS


def test_calendar_and_provenance():
    desk = almanac()
    calendar = desk["calendar"]
    assert len(calendar) == 365
    assert len(desk["cards"]) == 5
    assert len(EVENTS) == 5
    for i, (key, row) in enumerate(calendar.items()):
        assert key == (date(1967, 1, 1) + timedelta(days=i)).strftime("%m-%d")
        assert 0 <= row["moon"] <= 100
        assert {r["id"] for r in row["events"]} == {
            e.key for e in EVENTS if e.start <= key <= e.end
        }
        assert all(e["ref"].startswith("https://") for e in row["events"])
        card = desk["cards"][row["ad"]]
        assert card["first"] <= key and card["source"].startswith("https://")
        if "feast" in row:
            assert set(row["feast"]) == {"summary"}
            assert row["feast"]["summary"].strip()
        if "memory" in row:
            assert row["memory"]["year"] < 1967
        for person in row.get("births", []):
            assert person["year"] < 1967 and person["source"].startswith("https://")
        assert "games" not in row and "draws" not in row
    assert not next(e for e in calendar["06-08"]["events"] if e["id"] == "oriente-67")["update"]
    assert calendar["01-10"]["moon"] == 0 and calendar["01-26"]["moon"] == 100
    assert not calendar["06-15"]["films"][0]["estimated"]
    assert calendar["06-28"]["films"][0]["estimated"] and "films" not in calendar["06-29"]
    assert len(calendar["12-21"]["films"]) == 2
    assert "films" not in calendar["09-22"]
    assert len(calendar["12-27"]["births"]) == 2
    assert len(calendar["03-20"]["births"]) == 1
    mx, nl = desk["stations"]
    assert mx["days"]["01-11"] == {"mm": 4.5, "maximum": 6.5, "minimum": 0.3}
    assert nl["days"]["02-28"] is None and nl["days"]["03-01"]
    assert nl["days"]["12-27"]["mm"] == 0


@pytest.mark.django_db
def test_public_issues_and_read_only_density(client, settings):
    settings.PUBLIC_WEB = True
    call_command("seed_annual")
    page = client.get("/1967/12/27")
    assert page.status_code == 200
    html = page.content.decode()
    for text in ("Liturgia de hoy", "biblegateway.com", "extraordinaryform.org", "DHH", "Dios Habla Hoy"):
        assert text not in html
    assert "Misal de 1962" in html
    sources = html.split("<summary>Fuentes y mapas</summary>")[1].split("</details>")[0]
    for page_number in (44, 47):
        assert f"https://media.churchmusicassociation.org/pdf/missale62.pdf#page={page_number}" in sources
    assert "No se ha verificado el uso local en México en 1967" in sources
    assert "Historia documentada" not in html
    assert "Sin efeméride cotejada" not in html
    assert "Sin programación verificada" not in html
    assert "Editorial Arthexis · Horas locales." in html.split("<footer>")[1].split("</footer>")[0]
    assert "Almanaque del día" not in html and 'href="#desk"' not in html
    assert '<section id="desk" tabindex="-1" aria-label="Almanaque de la edición">' in html
    assert "SMN-CONAGUA · Observaciones históricas." in html
    assert "Reconstrucción editorial no oficial" in sources
    assert "Reconstrucción editorial no oficial" not in html.replace(sources, "")
    assert "Los anuncios son recreaciones de Arthexis" in sources
    assert "No consta que se publicaran en la fecha de la edición" in sources
    assert "No hay patrocinio actual" in sources
    assert "Selección de época. Sin anuncio" not in html
    assert "Recreación publicitaria" not in html
    assert "column('Mercados y precios')" in html and "deskData.quotes[id]" in html
    quotes = page.context["almanac"]["quotes"]
    minimum = next(q for q in quotes if q["label"] == "Mínimo general")
    assert minimum["place"] == "Área metropolitana de Monterrey" and minimum["amount"] == "24.25"
    assert "200016#page=155" in minimum["url"]
    assert len({q["label"] for q in quotes if q["group"] == "trade"}) == 2
    assert "add(box,'h2',ad.product)" in html
    assert page.context["almanac"] == almanac()
    assert sum(map(len, page.context["edition"]["days"].values())) == 1437
    assert "campaign" not in json.dumps(page.context["almanac"])
    assert client.get("/1967/12/27?drift=1").content == page.content
    assert client.get("/1967/mesa").status_code == 404
    out = StringIO()
    call_command("annual_coverage", stdout=out)
    rows = list(csv.DictReader(StringIO(out.getvalue())))
    assert len({r["fecha"] for r in rows}) == len(rows) == 365
    for field, total in {
        "noticias": 1436, "semblanzas": 1, "efemerides": 22, "nacimientos": 9,
        "santoral_dhh": 18, "en_curso": 201, "peliculas": 67, "estrenos": 5,
        "09048": 365, "19049": 306, "juegos": 0,
    }.items():
        assert sum(int(r[field]) for r in rows) == total
    assert sum(bool(r["prioridad"]) for r in rows) == 0


def test_reader_distinguishes_private_variants():
    template = "base/annual/index.html"
    historical = render_to_string(template, {"edition": {}, "desk": True})
    mixed = render_to_string(template, {
        "edition": {}, "desk": True, "campaign": {"name": "Prueba", "pk": 1},
    })
    assert "Historia documentada" not in historical
    for label in ("Historia documentada", "Ficción · versión alternativa",
                  "Ficción · relato independiente", "Texto alterado",
                  "Ficción · Prueba · privada", "Consultar la edición histórica del día"):
        assert label in mixed
    assert 'id="desk-data"' not in mixed


def test_markets_are_dated_local_references():
    from collections import Counter
    from decimal import Decimal

    from apps.annual.markets import QUOTES, selection

    calendar = almanac()["calendar"]
    previous = None
    seen = Counter()
    for key, row in calendar.items():
        day = date.fromisoformat("1967-" + key)
        assert row["market"] == selection(day) != previous
        previous = row["market"]
        items = [QUOTES[i] for i in previous]
        assert len(items) == len(set(previous)) == 4
        seen.update(previous)
        assert len({q["group"] for q in items}) >= 2
        for q in items:
            assert q["start"] <= day.isoformat() <= q["end"]
            if "observed" in q:
                assert q["observed"] == ("1967-12-31" if key == "12-31" else "1966-12-31")
            if q["group"] == "minimum" and q["currency"] == "USD":
                assert q["amount"] == ("1.25" if key < "02-01" else "1.40")
    assert set(seen) == set(range(len(QUOTES)))
    regular = [seen[i] for i,q in enumerate(QUOTES)
               if q["start"] <= "1967-01-01" and q["end"] >= "1967-12-30"]
    assert max(regular) - min(regular) <= 2
    assert QUOTES[0]["amount"] == "12.50" and QUOTES[0]["unit"] == "USD"
    for q in QUOTES:
        assert all(q.values()) and Decimal(q["amount"]) > 0
        assert q["url"].startswith("https://")
        assert q["currency"] in {"pesos mexicanos", "USD"}

def test_sparse_market_never_uses_future_data(monkeypatch):
    from apps.annual import markets

    monkeypatch.setattr(markets, "QUOTES", [markets.QUOTES[0], markets.QUOTES[3]])
    assert markets.selection(date(1967, 1, 1)) == [0]
    assert markets.selection(date(1967, 2, 1)) == [0, 1]
