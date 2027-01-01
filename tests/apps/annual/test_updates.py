"""Reader paths and editorial chronology, independent of installation time."""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.urls import resolve, reverse

from apps.annual import editor
from apps.annual.archive import BATCHES, bundled, dates
from apps.annual.feed import edition
from apps.annual.models import Article, Revision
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
    for page in ("0", "-1", "62", "abc", "999999999999"):
        assert client.get(url, {"page": page}).status_code == 404
    fallback = updates()
    assert len(fallback) == len({item.fragment for item in fallback}) == 1506
    assert sum(item.updated == datetime.fromisoformat(BATCHES["Published in #862"][0]) for item in fallback) == 461
    assert sum(item.updated == datetime.fromisoformat(BATCHES["Approved selection of 34"][0]) for item in fallback) == 34 - 7
    assert {item.fragment for item in fallback[682:684]} == {"nota-862-1967-02-12-0", "nota-862-1967-02-14-0"}
    assert all(item.updated == datetime.fromisoformat(BATCHES["Tlatelolco · febrero"][0]) for item in fallback[682:684])
    assert all(item.updated == datetime.fromisoformat(BATCHES["Historical chronicles XXIX"][0]) for item in fallback[662:682])
    assert all(item.updated == datetime.fromisoformat(BATCHES["Historical chronicles XXX"][0]) for item in fallback[637:662])
    assert all(item.updated == datetime.fromisoformat(BATCHES["Historical chronicles XXXI"][0]) for item in fallback[607:637])
    assert all(item.updated == datetime.fromisoformat(BATCHES["Historical chronicles XXXII"][0]) for item in fallback[557:607])
    assert all(item.updated == datetime.fromisoformat(BATCHES["Historical chronicles XXXIII"][0]) for item in fallback[493:557])
    assert all(item.updated == datetime.fromisoformat(BATCHES["Historical chronicles XXXIV"][0]) for item in fallback[403:493])
    assert all(item.updated == datetime.fromisoformat(BATCHES["Historical chronicles XXXV"][0]) for item in fallback[323:403])
    assert all(item.updated == datetime.fromisoformat(BATCHES["Historical chronicles XXXVI"][0]) for item in fallback[259:323])
    assert all(item.updated == datetime.fromisoformat(BATCHES["Historical chronicles XXXVII"][0]) for item in fallback[169:259])
    assert all(item.updated == datetime.fromisoformat(BATCHES["Historical chronicles XXXVIII"][0]) for item in fallback[69:169])
    assert all(item.updated == datetime.fromisoformat(BATCHES["Historical chronicles XXXIX"][0]) for item in fallback[:69])
    assert fallback[684].updated == datetime.fromisoformat(BATCHES["Historical chronicles XXVIII"][0])
    call_command("seed_annual")
    assert updates() == fallback
    call_command("seed_annual")
    assert updates() == fallback
    anchors = {}
    data = edition(anchors=anchors)
    targets = {fragment: (key, article["title"]) for key, stories in data["days"].items()
               for fragment, article in zip(anchors[key], stories, strict=True)}
    assert targets == {item.fragment: (item.day.strftime("%m-%d"), item.title) for item in fallback}
    for page in (1, 2, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61):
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
    editor.draft(state, pk, 1, day, None, None, dict(copy, provenance="Internal correction"))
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

    clock += timedelta(days=1)
    sources = ["https://example.org/", "https://example.org/second"]
    for version, ordered in ((4, sources), (5, sources[::-1])):
        editor.draft(state, pk, version - 1, day, None, None, dict(copy, title="Cambio", sources=ordered))
        editor.publish(state, pk, version, "historical", "sources")
        assert updates()[0].updated == clock
        clock += timedelta(days=1)


def test_every_seed_revision_has_evidence():
    call_command("seed_annual")
    _, _, batches = bundled()
    identities = set(Revision.objects.values_list("article__seed", "number"))
    assert set(batches) == set(BATCHES)
    assert len(identities) == sum(map(len, batches.values()))
    assert identities == dates(batches).keys()
    assert all(item.imported and item.updated for item in updates())


def test_missing_evidence_preserves_last_batch(client, monkeypatch):
    # Simulate adding XXXIX before recording the editorial commit.
    baseline = updates()
    label = "Historical chronicles XXXIX"
    record = BATCHES[label]
    monkeypatch.delitem(BATCHES, label)
    missing = updates()
    assert len(missing) == 1506
    assert missing[:-69] == baseline[69:]
    assert [item.fragment for item in missing[-69:]] == [item.fragment for item in baseline[:69]]
    assert all(item.imported and item.updated is None for item in missing[-69:])
    assert sum(map(len, edition()["days"].values())) == 1506
    call_command("seed_annual")
    call_command("seed_annual")
    assert updates() == missing
    for page, expected in ((57, 0), (58, 13), (59, 25), (60, 25), (61, 6)):
        assert client.get(reverse("annual-updates"), {"page": page}).content.count(b"Sin fecha acreditada") == expected
    for invalid in (("invalid", *record[1:]), (record[0], "", record[2]), (*record[:2], "wrong")):
        monkeypatch.setitem(BATCHES, label, invalid)
        assert updates() == missing
    monkeypatch.setitem(BATCHES, label, record)
    assert updates() == baseline


def test_change_to_visible_credit_is_public(admin_user, monkeypatch):
    call_command("seed_annual")
    state = SimpleNamespace(owner=admin_user, epoch=1)
    clock = datetime(2032, 1, 1, tzinfo=timezone.utc)
    monkeypatch.setattr("django.utils.timezone.now", lambda: clock)
    article = Article.objects.filter(seed__startswith="chronicle/").first()
    original = article.revision_set.get(number=1)
    day = article.edition_id.isoformat()
    copy = dict(title=original.title, body=original.body, place=original.place.name,
                category=original.category.name, provenance="Internal editorial note",
                sources=list(original.citation_set.order_by("pk").values_list("source__url", flat=True)))
    def story():
        return next(r for r in edition()["days"][day[5:]] if r["title"] == original.title)

    assert story()["credit"] == original.provenance
    editor.draft(state, article.pk, 1, day, None, None, copy)
    editor.publish(state, article.pk, 2, "historical", "withdraw old credit")
    assert "credit" not in story()
    assert updates()[0].updated == clock
    assert updates()[0].title == original.title
