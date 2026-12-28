from datetime import date
from types import SimpleNamespace

import pytest
from django.core.management import call_command

from apps.annual.feed import edition
from apps.annual.models import Article, PressCredit, PressIdentity, PressRecord, Review
from apps.annual.press import project

pytestmark = pytest.mark.django_db


def prepare():
    call_command("seed_annual")
    before = edition()
    call_command("seed_press")
    call_command("seed_press")
    assert PressRecord.objects.count() == 52 and edition() == before
    for p in PressRecord.objects.all():
        p.full_clean()
        Review.objects.create(revision=p.revision, note="Test only")
    Article.objects.filter(seed__startswith="press67/").update(published=1)


def test_publication_and_event_are_distinct():
    prepare()
    data = edition()["days"]
    notes = [x for x in data["10-24"] if x.get("press")]
    assert len(notes) == 2
    assert not any(x.get("press") for x in data["10-26"])
    forecast = notes[0]["press"]
    assert forecast["start"] == date(1967, 10, 26)
    assert forecast["authors"] == [{"text": "CONNIE SHERLEY", "url": ""}]
    assert notes[1]["press"]["authors"][0]["url"].endswith("/Associated_Press")
    assert "".join(x["text"] for x in forecast["parts"]) == notes[0]["body"]
    assert len([x for x in forecast["parts"] if x.get("url")]) == 1
    assert data["09-19"][-2]["press"]["authors"] == []
    assert data["09-19"][-2]["press"]["start"] == date(1967, 9, 12)


def test_multiple_credits_no_private_or_unsafe_links():
    prepare()
    p = PressRecord.objects.get(revision__article__seed="press67/visit")
    PressCredit.objects.create(
        record=p,
        identity=PressIdentity.objects.create(
            name="Test", wikipedia="https://es.wikipedia.org.example.com/wiki/Test"
        ),
        printed="Otra firma",
        role="signature",
        position=1,
    )
    result = project(p, p.revision)
    assert result["authors"][1] == {"text": "Otra firma", "url": ""}
    assert project(p, SimpleNamespace(article=SimpleNamespace(campaign_id=1))) is None
    assert (
        project(p, SimpleNamespace(article=SimpleNamespace(campaign_id=None), pk=-1))
        is None
    )


def test_birthday_selection_and_profiles():
    from apps.annual.models import NotableBirth
    from apps.annual.press import birthdays

    prepare()
    assert not birthdays()
    NotableBirth.objects.update(approved=True)
    shown = birthdays()
    assert {k: len(v) for k, v in shown.items()} == dict.fromkeys(
        ["02-12", "03-20", "07-06", "09-26", "12-27"], 2
    )
    assert shown["03-20"][1]["year"] == 1911
    assert shown["09-26"][0]["year"] == 1897
    NotableBirth.objects.update(confirmed=False)
    assert not birthdays()
    days = edition()["days"]
    assert "56 años" in days["03-20"][-1]["body"]
    assert "70 años" in days["09-26"][-1]["body"]
    assert days["12-08"][-1]["press"]["start"] == date(1968, 1, 1)


def test_contemporary_batch_dates_credits_and_priority():
    from apps.annual.management.commands.seed_press import GAZETTE
    from urllib.parse import parse_qs, urlsplit

    prepare()
    result = edition()
    days = result["days"]
    targets = {row[0] for row in GAZETTE} | {"01-01", "10-15"}
    assert len(targets) == 29
    for key in targets:
        assert len(days[key]) == 2 and key not in result["agenda"]
        note = days[key][-1]
        record = note["press"]
        assert record["issued"] == "1967-" + key
        if key in ("01-01", "10-15"):
            assert record["authors"][0]["url"].endswith("/Pablo_VI")
            continue
        assert record["authors"] == []
        if key != "02-06":
            assert record["start"] is None
        for link in note["refs"][1:]:
            address = urlsplit(link)
            assert address.hostname == "dof.gob.mx"
            assert parse_qs(address.query)["fecha"] == [f"{key[3:]}/{key[:2]}/1967"]
    assert days["02-06"][-1]["press"]["start"] == date(1966, 10, 17)
    pair = days["05-16"][-1]
    assert len(pair["refs"]) == 3
    assert pair["press"]["parts"][1]["url"].endswith("/Manuel_Barbachano_Ponce")


def test_periodicals_keep_the_column_date_and_original_credit():
    prepare()
    days = edition()["days"]
    critique = days["06-07"][-1]["press"]
    assert critique["issued"] == "1967-06-07" and critique["start"] is None
    assert critique["genre"] == "Opinión" and critique["authors"][0]["url"].endswith(
        "/Rafael_Solana"
    )
    assert days["08-10"][-1]["press"]["authors"] == [
        {"text": "Armando de Maria y Campos", "url": ""}
    ]
    assert days["09-27"][-1]["press"]["authors"][0]["text"] == "UPI"
    assert days["07-13"][-1]["press"]["authors"] == []
    assert days["12-21"][-1]["press"]["start"] is None
