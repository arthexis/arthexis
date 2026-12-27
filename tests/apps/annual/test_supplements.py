from datetime import date
from urllib.parse import parse_qs, urlsplit

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import override_settings

from apps.annual.models import AlmanacNote, FilmOpening, HistoricalDraw, HistoricalPrize
from apps.annual.supplements import supplements

pytestmark = pytest.mark.django_db


@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_read_only_public_extras(client):
    call_command("seed_supplements")
    call_command("seed_supplements")
    assert not supplements()
    assert AlmanacNote.objects.count() == 30
    assert FilmOpening.objects.count() == 4
    for row in [*AlmanacNote.objects.all(), *FilmOpening.objects.all()]:
        row.full_clean()
    AlmanacNote.objects.update(approved=True)
    FilmOpening.objects.update(approved=True)
    data = supplements()
    assert sum("memory" in row for row in data.values()) == 20
    assert sum("feast" in row for row in data.values()) == 10
    assert sum("films" in row for row in data.values()) == 48
    assert not any("draws" in row for row in data.values())
    assert data["02-02"]["memory"]["year"] == 1848
    assert data["02-02"]["feast"]["year"] == 1967
    url = urlsplit(data["03-26"]["feast"]["url"])
    assert url.hostname == "www.biblegateway.com"
    assert parse_qs(url.query) == {
        "version": ["DHH"],
        "search": ["1 Corintios 5:7-8; Marcos 16:1-7"],
    }
    assert data["05-14"]["feast"]["summary"].endswith("Pentecostés")
    assert not data["08-17"]["films"][0]["estimated"]
    assert data["08-30"]["films"][0]["estimated"]
    assert "films" not in data.get("08-31", {})
    assert len(data["12-25"]["films"]) == 2
    assert len(data["12-31"]["films"]) == 1
    page = client.get("/1967?fecha=02-02&drift=1")
    assert page.context["extras"] == data
    assert "Liturgia de hoy" in page.content.decode()
    FilmOpening.objects.filter(start=date(1967, 8, 17)).update(
        last_confirmed=date(1967, 8, 18)
    )
    assert not supplements()["08-18"]["films"][0]["estimated"]
    assert "films" not in supplements().get("08-19", {})


def test_synthetic_draw():
    url = "https://example.org/evidence"
    draw = HistoricalDraw.objects.create(
        issue=date(1967, 1, 2), series="Ejemplo", source=url
    )
    assert not supplements()
    draw.approved = True
    draw.save()
    for n in ["001", "002", "003"]:
        HistoricalPrize.objects.create(draw=draw, source=url, label="Ejemplo", ticket=n)
    assert supplements()["01-02"]["draws"][0]["prizes"] == []
    HistoricalPrize.objects.exclude(ticket="003").update(approved=True)
    rows = supplements()["01-02"]["draws"][0]["prizes"]
    assert [r["ticket"] for r in rows] == ["001", "002"]
    HistoricalDraw.objects.update(source="javascript:alert(1)")
    assert not supplements()
    with pytest.raises(IntegrityError), transaction.atomic():
        HistoricalDraw.objects.update(issue=date(1968, 1, 1))
