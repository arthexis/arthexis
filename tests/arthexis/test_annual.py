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
    assert client.get("/1967/").content == page.content
    assert client.post("/1967").status_code == 405
    assert b'https://arthexis.com/1967"' in page.content
    data = page.context["edition"]
    assert set(data["days"]) == {
        (date(1967, 1, 1) + timedelta(days=i)).strftime("%m-%d") for i in range(365)
    }
    for stories in data["days"].values():
        assert stories
        for story in stories:
            assert set(story) - {"credit"} == {"title", "place", "section", "body", "refs"}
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
                if parts.path == "/nota_to_pdf.php":
                    # The Chimalapas execution followed publication by five days.
                    assert key == "03-21"
                    assert parse_qs(parts.query) == {"edicion": ["MAT"], "fecha": ["16/03/1967"]}
                    cited_by = [item for item in stories if url in item["refs"]]
                    assert len(cited_by) == 1
                    assert "Chimalapas" in cited_by[0]["title"]
                    assert "Fecha de ejecución" in cited_by[0]["credit"]
                    assert "16 de marzo de 1967" in cited_by[0]["credit"]
                    continue
                if parts.path == "/nota_to_imagen_fs.php":
                    query = parse_qs(parts.query)
                    assert query["fecha"] == [edition.strftime("%d/%m/%Y")]
                    assert query["codnota"][0].isdigit() and query["cod_diario"][0].isdigit()
                    continue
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
