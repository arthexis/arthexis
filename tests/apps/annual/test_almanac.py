import csv
import json
from datetime import date, timedelta
from io import StringIO
from urllib.parse import parse_qs, urlsplit

import pytest
from django.core.management import call_command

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
            url = urlsplit(row["feast"]["url"])
            assert url.hostname == "www.biblegateway.com"
            assert parse_qs(url.query) == {"version": ["DHH"], "search": [row["feast"]["passages"]]}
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
    page = client.get("/1967?fecha=12-27")
    assert page.status_code == 200
    assert "Liturgia de hoy" in page.content.decode()
    assert page.context["almanac"] == almanac()
    assert sum(map(len, page.context["edition"]["days"].values())) == 550
    assert "campaign" not in json.dumps(page.context["almanac"])
    assert client.get("/1967?fecha=12-27&drift=1").content == page.content
    assert client.get("/1967/mesa").status_code == 404
    out = StringIO()
    call_command("annual_coverage", stdout=out)
    rows = list(csv.DictReader(StringIO(out.getvalue())))
    assert len({r["fecha"] for r in rows}) == len(rows) == 365
    for field, total in {
        "noticias": 549, "semblanzas": 1, "efemerides": 22, "nacimientos": 9,
        "santoral_dhh": 18, "en_curso": 201, "peliculas": 67, "estrenos": 5,
        "09048": 365, "19049": 306, "juegos": 0,
    }.items():
        assert sum(int(r[field]) for r in rows) == total
    assert sum(bool(r["prioridad"]) for r in rows) == 191
