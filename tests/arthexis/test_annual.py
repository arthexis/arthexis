import json
from datetime import date, timedelta
from urllib.parse import urlsplit

import pytest
from django.test import override_settings
from django.urls import reverse

pytestmark = pytest.mark.django_db


@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_annual_public_calendar(client):
    assert reverse("annual-1967") == "/1967"
    page = client.get("/1967?fecha=12-27")
    assert page.status_code == 200
    assert client.get("/1967/?fecha=12-27").content == page.content
    assert client.post("/1967").status_code == 405
    assert b'https://arthexis.com/1967"' in page.content
    data = page.context["edition"]
    assert set(data["days"]) == {
        (date(1967, 1, 1) + timedelta(days=i)).strftime("%m-%d") for i in range(365)
    }
    for stories in data["days"].values():
        assert stories
        for story in stories:
            assert set(story) == {"title", "place", "section", "body", "refs"}
            assert story["section"] not in {"Nacimiento", "Fallecimiento"}
            assert story["refs"]
            assert all(urlsplit(url).scheme == "https" for url in story["refs"])
    for listings in data["agenda"].values():
        for listing in listings:
            assert set(listing) == {"m", "t", "p", "v", "h", "u"}
            assert urlsplit(listing["u"]).scheme == "https"
    assert "hipotética" not in json.dumps(data, ensure_ascii=False)


@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_dated_sources_match_their_editions(client):
    from urllib.parse import parse_qs, unquote

    data = client.get("/1967").context["edition"]
    for key, stories in data["days"].items():
        assert all(item["section"] != "Archivo" for item in stories)
        month, day = key.split("-")
        edition = date(1967, int(month), int(day))
        sources = [url for item in stories for url in item["refs"]]
        sources.extend(item["u"] for item in data["agenda"].get(key, []))
        for url in sources:
            parts = urlsplit(url)
            if parts.hostname == "dof.gob.mx":
                assert parse_qs(parts.query) == {
                    "year": ["1967"], "month": [month], "day": [day]
                }
            if parts.hostname == "en.wikipedia.org":
                import calendar

                expected = (
                    f"{calendar.month_name[edition.month]}_{edition.day},_1967_"
                    f"({calendar.day_name[edition.weekday()]})"
                )
                assert unquote(parts.fragment) == expected
    months = {key[:2] for key in data["days"]}
    assert set(data["agenda"]) <= set(data["days"]) | months


@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_annual_bundled_fonts(client):
    import re

    page = client.get("/1967").content.decode()
    urls = re.findall(r'url\("([^"]+)"\) format\("woff2"\)', page)
    assert len(set(urls)) == 4
    assert page.count("font-display: swap") == 4
    size = 0
    for url in urls:
        assert url.startswith("/1967/fonts/")
        response = client.get(url)
        assert response.status_code == 200
        assert response["Content-Type"] == "font/woff2"
        assert response.content.startswith(b"wOF2")
        assert "max-age=86400" in response["Cache-Control"]
        size += len(response.content)
    assert size < 100 * 1024
    assert client.head(urls[0]).status_code == 200
    assert client.post(urls[0]).status_code == 405
    assert client.get("/1967/fonts/unknown.woff2").status_code == 404
    credits = reverse("annual-font-licenses")
    assert credits in page
    license_text = client.get(credits).content.decode()
    assert license_text.count("This Font Software is licensed under the SIL Open Font License") == 4
    for family in ("Alfa Slab One", "Oswald", "Source Serif 4", "Archivo Narrow"):
        assert family in license_text
    assert "/1967/fonts/" not in client.get("/").content.decode()


@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_weather_1967(client):
    page = client.get("/1967?fecha=01-11")
    html = page.content.decode()
    assert "SMN-CONAGUA" in html and "Reconstrucción editorial no oficial" in html
    assert "https://wwwsmn.conagua.gob.mx/es/terminos-y-condiciones" in html
    rows = page.context["observations"]
    assert [r["code"] for r in rows] == ["09048", "19049"]
    for station in rows:
        assert station["url"].endswith(f"/dia{station['code']}.txt")
        assert set(station["days"]) == set(page.context["edition"]["days"])
        for key, row in station["days"].items():
            if station["code"] == "19049" and key < "03-01":
                assert row is None
            else:
                assert set(row) == {"mm", "maximum", "minimum"}
                assert row["mm"] >= 0 and row["minimum"] <= row["maximum"]
    capital, north = (r["days"] for r in rows)
    assert capital["01-11"] == {"mm": 4.5, "maximum": 6.5, "minimum": 0.3}
    assert capital["12-27"] == {"mm": 0, "maximum": 21.4, "minimum": 3.2}
    assert north["12-27"] == {"mm": 0, "maximum": 24, "minimum": 2}
    assert capital["12-31"] == {"mm": 0, "maximum": 23, "minimum": 6.3}
    assert north["12-31"] == {"mm": 0, "maximum": 15, "minimum": 7}
