from collections import Counter

import pytest
from django.core.management import call_command
from django.test import override_settings

from apps.annual.coverage import coverage
from apps.annual.feed import edition
from apps.annual.models import (
    Article,
    Revision,
    Review,
    FilmOpening,
    PeriodProduct,
    NotableBirth,
    AlmanacNote,
)


@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_combined_reader(client):
    call_command("seed_annual")
    baseline = edition()
    for command in (
        "newsroom",
        "newsroom",
        "press",
        "games",
        "notices",
        "products",
        "supplements",
    ):
        call_command("seed_" + command)
    assert Article.objects.filter(seed__startswith="desk67/").count() == 112
    assert edition() == baseline
    assert Counter(r["unique_news"] for r in coverage()) == {1: 269, 2: 94, 3: 2}
    # Exercise the combined reader inside a rolled-back test transaction only.
    for item in Revision.objects.filter(article__published=0):
        Review.objects.create(revision=item, note="Test only")
    Article.objects.filter(published=0).update(published=1)
    for model in (FilmOpening, PeriodProduct, NotableBirth, AlmanacNote):
        model.objects.update(approved=True)
    rows = coverage()
    assert len(rows) == len(edition()["days"]) == 365
    assert sum(r["profiles"] for r in rows) == 2
    assert sum(r["unique_news"] for r in rows) == 625
    assert sum(r["unique_news"] == 1 for r in rows) == 141
    assert sum(r["unique_news"] == 1 and not r["listings"] for r in rows) == 119
    assert sum(r["games"] for r in rows) == 11
    assert sum(r["notices"] for r in rows) == 26
    response = client.get("/1967?fecha=01-10")
    assert response.status_code == 200
    assert "Precios oficiales para el gas" in response.content.decode()


def test_fourth_issue_sources():
    import json
    from pathlib import Path
    from urllib.parse import parse_qs, urlsplit

    rows = json.loads(Path("docs/annual/fourth.json").read_text(encoding="utf8"))
    assert len(rows) == len({row["title"] for row in rows.values()}) == 15
    for day, row in rows.items():
        assert all(urlsplit(url).scheme == "https" for url in row["refs"])
        if row["section"] == "Diario Oficial":
            month, number = day.split("-")
            image, index = map(urlsplit, row["refs"])
            assert image.hostname == index.hostname == "dof.gob.mx"
            assert parse_qs(image.query)["fecha"] == [f"{number}/{month}/1967"]
            assert parse_qs(index.query) == dict(
                day=[number], month=[month], year=["1967"]
            )


def test_sixth_batch_targets_distinct_issues_without_daily_listings():
    import json
    from pathlib import Path
    from urllib.parse import urlsplit

    from apps.annual.management.commands._periodicals import periodicals

    base = json.loads(Path("arthexis/annual.json").read_text(encoding="utf8"))
    events = json.loads(Path("docs/annual/sixth.json").read_text(encoding="utf8"))
    sources = {day: row["refs"] for day, row in events.items()}
    for row in periodicals():
        assert row[1] not in sources
        sources[row[1]] = row[10]
    assert len(sources) == 36
    for day, refs in sources.items():
        assert len(base["days"][day]) == 1 and day not in base["agenda"]
        assert refs and all(urlsplit(url).scheme == "https" for url in refs)
        assert not set(refs).intersection(base["days"][day][0]["refs"])
