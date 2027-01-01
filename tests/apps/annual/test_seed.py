import json
from importlib import resources

import pytest
from django.core.management import call_command

from apps.annual.feed import edition
from apps.annual.models import Article, Edition, Listing, Review


@pytest.mark.django_db
def test_replay_preserves_complete_public_projection(django_assert_num_queries, settings):
    settings.PUBLIC_WEB = True
    fallback = edition()
    call_command("seed")
    call_command("seed_annual")
    assert Edition.objects.count() == 365
    assert Article.objects.count() == 1506
    assert Review.objects.count() == 1515
    assert Listing.objects.count() == 60
    expected = json.loads(resources.files("arthexis").joinpath("annual.json").read_text())
    with django_assert_num_queries(3):
        actual = edition()
    assert actual == fallback
    assert actual["agenda"] == expected["agenda"]
    added = []
    for day, original in expected["days"].items():
        start = 1 if day in {"02-12", "02-14"} else 0
        assert actual["days"][day][start:len(original)] == original[start:]
        added.extend(actual["days"][day][len(original):])
    assert len(added) == 1043
    assert all(row["refs"] and row["credit"].startswith("Síntesis de Arthexis") for row in added)
    assert sum(row["section"] == "Semblanza reconstruida" for row in added) == 1
    assert len(actual["days"]["01-19"][-2]["refs"]) == 2
    distinctions, = [row for row in actual["days"]["11-24"] if row["title"] == "La Universidad reglamenta sus distinciones"]
    assert "Diana Baca" in distinctions["credit"]
    radio = [row for row in actual["days"]["11-07"] if row["title"] == "Solicitud de radio en Guadalajara"]
    assert len(radio) == 1 and "1966-11-04" in radio[0]["credit"]


@pytest.mark.django_db
def test_chronicles_preserve_all_earlier_copy_and_citations():
    from apps.annual.chronicles import ADDITIONS, TWENTIETH_BATCH, expanded
    from apps.annual.selection import selection

    call_command("seed_annual")
    days = edition()["days"]
    tigres = TWENTIETH_BATCH["07-09", "tigres-ciudad-madero"]
    assert len(tigres["refs"]) == 2
    assert "Universidad de Nuevo León" in tigres["body"]
    assert "Orizaba" not in tigres["body"]
    assert any("Orizaba" in row["title"] for row in days["07-13"])
    originals = selection()
    updates = expanded()
    assert len(updates) == 7 and len(ADDITIONS) == 148
    for key, row in originals.items():
        article = Article.objects.get(seed="review34/1967-" + key)
        first = article.revision_set.get(number=1)
        assert first.body == row["body"]
        assert first.provenance == row["credit"]
        assert set(first.citation_set.values_list("source__url", flat=True)) == set(row["refs"])
        assert article.published == article.version == (2 if key in updates else 1)
        assert updates.get(key, row) in days[key]
    for key, row in ADDITIONS.items():
        assert days[key].count(row) == 1
        assert row["refs"] and row["credit"]
    for key in (
        "01-12 02-16 02-20 06-03 06-08 07-08 07-15 07-21 "
        "08-12 08-16 09-23 10-23 11-11 11-15 11-28 12-16"
    ).split():
        expected = {"12-16": 5, "02-16": 5, "01-12": 5, "02-20": 5, "06-03": 5, "06-08": 5, "07-08": 5, "07-15": 5,
                    "07-21": 5, "08-12": 5, "08-16": 5, "09-23": 5, "10-23": 5, "11-11": 5, "11-15": 5, "11-28": 5}
        assert len(days[key]) == expected.get(key, 3)
        original, addition = days[key][:2]
        assert original["section"] in ("Diario Oficial", "Publicación oficial")
        assert addition == ADDITIONS[key]
        assert "1967" in addition["credit"]
        assert all(url.startswith("https://") for url in addition["refs"])
    counts = [sum(r["section"] not in ("Semblanza reconstruida", "Diario Oficial", "Publicación oficial")
                  and not any("dof.gob.mx" in url for url in r["refs"]) for r in items)
              for items in days.values()]
    assert counts.count(0) == 0
    # The June 24 report remains in Televisión, but its DOF reference excludes it here.
    canal = next(r for r in days["06-24"] if r["section"] == "Televisión")
    assert "https://dof.gob.mx/index_111.php?day=24&month=06&year=1967" in canal["refs"]
    # The 28 December announcement also cites the DOF. Keep the non-gazette deficit.
    wage, = [r for r in days["12-28"] if r["section"] == "Economía"]
    assert "de $24.25 a $27.50 el primero de enero de 1968" in wage["body"]
    assert "https://dof.gob.mx/index.php?day=28&month=12&year=1967" in wage["refs"]
    assert wage not in days["12-31"]
    assert sum(max(0, 2 - count) for count in counts) == 0


@pytest.mark.django_db
def test_replay_leaves_unpublished_edits_alone(monkeypatch):
    from apps.annual.management.commands import seed_annual
    from apps.annual.models import Revision

    with monkeypatch.context() as initial:
        initial.setattr(seed_annual, "expanded", lambda: {})
        initial.setattr(seed_annual, "ADDITIONS", {})
        initial.setattr(seed_annual, "THIRTEENTH_BATCH", {})
        initial.setattr(seed_annual, "FOURTEENTH_BATCH", {})
        initial.setattr(seed_annual, "FIFTEENTH_BATCH", {})
        initial.setattr(seed_annual, "SIXTEENTH_BATCH", {})
        initial.setattr(seed_annual, "SEVENTEENTH_BATCH", {})
        initial.setattr(seed_annual, "EIGHTEENTH_BATCH", {})
        initial.setattr(seed_annual, "NINETEENTH_BATCH", {})
        initial.setattr(seed_annual, "TWENTIETH_BATCH", {})
        initial.setattr(seed_annual, "TWENTY_FIRST_BATCH", {})
        initial.setattr(seed_annual, "TWENTY_SECOND_BATCH", {})
        initial.setattr(seed_annual, "TWENTY_THIRD_BATCH", {})
        initial.setattr(seed_annual, "TWENTY_FOURTH_BATCH", {})
        initial.setattr(seed_annual, "TWENTY_SIXTH_BATCH", {})
        initial.setattr(seed_annual, "TWENTY_SEVENTH_BATCH", {})
        initial.setattr(seed_annual, "TWENTY_EIGHTH_BATCH", {})
        initial.setattr(seed_annual, "TWENTY_NINTH_BATCH", {})
        initial.setattr(seed_annual, "THIRTIETH_BATCH", {})
        initial.setattr(seed_annual, "THIRTY_FIRST_BATCH", {})
        initial.setattr(seed_annual, "THIRTY_SECOND_BATCH", {})
        initial.setattr(seed_annual, "THIRTY_THIRD_BATCH", {})
        initial.setattr(seed_annual, "THIRTY_FOURTH_BATCH", {})
        initial.setattr(seed_annual, "THIRTY_FIFTH_BATCH", {})
        initial.setattr(seed_annual, "THIRTY_SIXTH_BATCH", {})
        initial.setattr(seed_annual, "THIRTY_SEVENTH_BATCH", {})
        initial.setattr(seed_annual, "THIRTY_EIGHTH_BATCH", {})
        initial.setattr(seed_annual, "THIRTY_NINTH_BATCH", {})
        initial.setattr(seed_annual, "TWENTY_FIFTH_BATCH", {})
        seed_annual.seed()
    assert Article.objects.count() == 497
    article = Article.objects.get(seed="review34/1967-01-02")
    first = article.revision_set.get(number=1)
    Revision.objects.create(article=article, number=2, title=first.title, body="Draft",
                            category=first.category, place=first.place, provenance="Internal")
    Article.objects.filter(pk=article.pk).update(version=2)
    seed_annual.seed()
    article.refresh_from_db()
    assert (article.published, article.version) == (1, 2)
    assert article.revision_set.get(number=2).body == "Draft"
    stories = edition()["days"]["01-02"]
    assert [story["body"] for story in stories if story["title"] == first.title] == [first.body]
    assert all(story["body"] != "Draft" for story in stories)
    assert Article.objects.filter(version=2, published=2).count() == 8


@pytest.mark.django_db
@pytest.mark.parametrize("previous", [509, 525, 542, 550, 557, 572, 588, 603, 618, 631, 639, 645, 651, 659, 664, 674, 686, 697, 707, 717, 727, 740, 758, 772, 784, 785, 807])
def test_batch_upgrade_preserves_existing_stories(monkeypatch, previous):
    from apps.annual.chronicles import EIGHTH_BATCH, ELEVENTH_BATCH, FIFTH_BATCH, FIRST_BATCH, FOURTH_BATCH, NINTH_BATCH, SECOND_BATCH, SEVENTH_BATCH, SIXTH_BATCH, TENTH_BATCH, THIRD_BATCH, TWELFTH_BATCH
    from apps.annual.management.commands import seed_annual

    assert FIRST_BATCH.keys().isdisjoint(SECOND_BATCH)
    prior = FIRST_BATCH | SECOND_BATCH
    assert prior.keys().isdisjoint(THIRD_BATCH)
    through_third = prior | THIRD_BATCH
    assert through_third.keys().isdisjoint(FOURTH_BATCH)
    through_fourth = through_third | FOURTH_BATCH
    assert through_fourth.keys().isdisjoint(FIFTH_BATCH)
    through_fifth = through_fourth | FIFTH_BATCH
    assert through_fifth.keys().isdisjoint(SIXTH_BATCH)
    through_sixth = through_fifth | SIXTH_BATCH
    assert through_sixth.keys().isdisjoint(SEVENTH_BATCH)
    through_seventh = through_sixth | SEVENTH_BATCH
    assert through_seventh.keys().isdisjoint(EIGHTH_BATCH)
    through_eighth = through_seventh | EIGHTH_BATCH
    assert through_eighth.keys().isdisjoint(NINTH_BATCH)
    through_ninth = through_eighth | NINTH_BATCH
    assert through_ninth.keys().isdisjoint(TENTH_BATCH)
    through_tenth = through_ninth | TENTH_BATCH
    assert through_tenth.keys().isdisjoint(ELEVENTH_BATCH)
    through_eleventh = through_tenth | ELEVENTH_BATCH
    assert through_eleventh.keys().isdisjoint(TWELFTH_BATCH)
    through_twelfth = through_eleventh | TWELFTH_BATCH
    baselines = {509: FIRST_BATCH, 525: prior, 542: through_third, 550: through_fourth, 557: through_fifth, 572: through_sixth, 588: through_seventh, 603: through_eighth, 618: through_ninth, 631: through_tenth, 639: through_eleventh, 645: through_twelfth, 651: through_twelfth, 659: through_twelfth, 664: through_twelfth, 674: through_twelfth, 686: through_twelfth, 697: through_twelfth, 707: through_twelfth, 717: through_twelfth, 727: through_twelfth, 740: through_twelfth, 758: through_twelfth, 772: through_twelfth, 784: through_twelfth, 785: through_twelfth, 807: through_twelfth}
    with monkeypatch.context() as patch:
        patch.setattr(seed_annual, "ADDITIONS", baselines[previous])
        patch.setattr(seed_annual, "TWENTY_NINTH_BATCH", {})
        patch.setattr(seed_annual, "THIRTIETH_BATCH", {})
        patch.setattr(seed_annual, "THIRTY_FIRST_BATCH", {})
        patch.setattr(seed_annual, "THIRTY_SECOND_BATCH", {})
        patch.setattr(seed_annual, "THIRTY_THIRD_BATCH", {})
        patch.setattr(seed_annual, "THIRTY_FOURTH_BATCH", {})
        patch.setattr(seed_annual, "THIRTY_FIFTH_BATCH", {})
        patch.setattr(seed_annual, "THIRTY_SIXTH_BATCH", {})
        patch.setattr(seed_annual, "THIRTY_SEVENTH_BATCH", {})
        patch.setattr(seed_annual, "THIRTY_EIGHTH_BATCH", {})
        patch.setattr(seed_annual, "THIRTY_NINTH_BATCH", {})
        patch.setattr(seed_annual, "TWENTY_EIGHTH_BATCH", {})
        if previous < 807:
            patch.setattr(seed_annual, "TWENTY_SEVENTH_BATCH", {})
        if previous < 785:
            patch.setattr(seed_annual, "TWENTY_SIXTH_BATCH", {})
        if previous < 784:
            patch.setattr(seed_annual, "TWENTY_FIFTH_BATCH", {})
        if previous < 772:
            patch.setattr(seed_annual, "TWENTY_FOURTH_BATCH", {})
        if previous < 758:
            patch.setattr(seed_annual, "TWENTY_THIRD_BATCH", {})
        if previous < 740:
            patch.setattr(seed_annual, "TWENTY_SECOND_BATCH", {})
        if previous < 727:
            patch.setattr(seed_annual, "TWENTY_FIRST_BATCH", {})
        if previous < 717:
            patch.setattr(seed_annual, "TWENTIETH_BATCH", {})
        if previous < 707:
            patch.setattr(seed_annual, "NINETEENTH_BATCH", {})
        if previous < 697:
            patch.setattr(seed_annual, "EIGHTEENTH_BATCH", {})
        if previous < 686:
            patch.setattr(seed_annual, "SEVENTEENTH_BATCH", {})
        if previous < 674:
            patch.setattr(seed_annual, "SIXTEENTH_BATCH", {})
        if previous < 664:
            patch.setattr(seed_annual, "FIFTEENTH_BATCH", {})
        if previous < 659:
            patch.setattr(seed_annual, "FOURTEENTH_BATCH", {})
        if previous < 651:
            patch.setattr(seed_annual, "THIRTEENTH_BATCH", {})
        call_command("seed_annual")
    before = edition()
    assert sum(map(len, before["days"].values())) == previous
    reviews = list(Review.objects.order_by("pk").values())
    call_command("seed_annual")
    call_command("seed_annual")
    assert Review.objects.filter(note="Historical chronicles II").count() == 16
    assert list(Review.objects.order_by("pk").values()[:len(reviews)]) == reviews
    assert Review.objects.filter(note="Historical chronicles III").count() == 17
    if previous == 509:
        for date_key, item in SECOND_BATCH.items():
            before["days"][date_key].append(item)
    assert len({r["title"] for r in THIRD_BATCH.values()}) == 17
    assert Review.objects.filter(note="Historical chronicles IV").count() == 8
    assert set(FOURTH_BATCH) == set("02-09 02-23 03-04 03-12 06-04 06-18 07-14 07-17".split())
    assert Review.objects.filter(note="Historical chronicles V").count() == 7
    assert set(FIFTH_BATCH) == set("01-18 02-05 04-11 06-05 07-13 08-28 10-19".split())
    assert Review.objects.filter(note="Historical chronicles VI").count() == 15
    assert set(SIXTH_BATCH) == set(
        "01-16 01-24 01-25 03-07 03-20 03-28 04-25 05-23 07-07 07-11 09-20 10-04 10-20 10-26 12-05".split()
    )
    assert Review.objects.filter(note="Historical chronicles VII").count() == 16
    assert set(SEVENTH_BATCH) == set(
        "01-30 02-10 03-27 05-02 06-19 06-23 06-29 06-30 07-02 07-28 07-30 08-01 08-30 09-10 09-22 09-29".split()
    )
    assert Review.objects.filter(note="Historical chronicles VIII").count() == 15
    assert Review.objects.filter(note="Historical chronicles IX").count() == 15
    assert Review.objects.filter(note="Historical chronicles X").count() == 13
    assert Review.objects.filter(note="Historical chronicles XI").count() == 8
    assert Review.objects.filter(note="Historical chronicles XII").count() == 6
    assert set(TWELFTH_BATCH) == set("04-03 05-27 05-29 07-03 07-24 12-31".split())
    assert set(ELEVENTH_BATCH) == set(
        "03-30 04-13 04-21 05-01 06-09 06-24 09-03 11-25".split()
    )
    assert set(TENTH_BATCH) == set(
        "02-14 03-09 03-10 03-17 03-29 04-16 07-05 08-03 09-07 11-04 11-10 11-20 12-09".split()
    )
    assert set(NINTH_BATCH) == set(
        "01-10 01-29 01-31 02-04 04-12 05-12 06-06 06-07 06-16 06-20 06-22 07-12 07-25 08-24 12-25".split()
    )
    assert set(EIGHTH_BATCH) == set(
        "01-21 01-26 02-02 03-31 04-15 05-05 05-14 06-02 07-18 08-10 09-09 10-27 11-05 11-22 12-21".split()
    )
    assert "AP/AFNB" in EIGHTH_BATCH["12-21"]["credit"]
    assert "sepelio el 10" in EIGHTH_BATCH["08-10"]["credit"]
    for key, record in (SEVENTH_BATCH | EIGHTH_BATCH | NINTH_BATCH | TENTH_BATCH | ELEVENTH_BATCH | TWELFTH_BATCH).items():
        assert record["credit"].startswith("Síntesis de Arthexis · Reconstrucción del ")
        assert len(before["days"][key]) == (2 if key in baselines[previous] else 1)
        assert not before["agenda"].get(key)
        assert len(set(record["refs"])) == len(record["refs"])
    if previous < 572:
        for key in SIXTH_BATCH:
            assert len(before["days"][key]) == 1 and not before["agenda"].get(key)
    pending = {day: row for day, row in (THIRD_BATCH | FOURTH_BATCH | FIFTH_BATCH | SIXTH_BATCH | SEVENTH_BATCH | EIGHTH_BATCH | NINTH_BATCH | TENTH_BATCH | ELEVENTH_BATCH | TWELFTH_BATCH).items()
               if day not in baselines[previous]}
    for date_key, item in pending.items():
        others = [r for r in before["days"][date_key]
                  if r["section"] not in ("Diario Oficial", "Publicación oficial", "Semblanza reconstruida")
                  and not any("dof.gob.mx" in u for u in r["refs"])]
        assert len(others) == 1 and item["title"] != others[0]["title"]
        if date_key in FOURTH_BATCH and date_key < "06-01":
            assert f"El Norte, Monterrey, 1967-{date_key}" in item["credit"]
            assert "Referencia indirecta" in item["credit"]
            assert "Firma periodística sin verificar" in item["credit"]
        elif date_key == "10-04":
            assert "Prensa Israelita, México, 1967-10-04" in item["credit"]
            assert "OJI" in item["credit"]
        elif date_key in ("04-11", "06-05"):
            assert f"1967-{date_key}" in item["credit"]
            assert "Referencia indirecta" in item["credit"]
        else:
            assert "Reconstrucción del " in item["credit"] and "1967" in item["credit"]
        assert all(u.startswith("https://") for u in item["refs"])
        before["days"][date_key].append(item)
    assert Review.objects.filter(note="Historical chronicles XIII").count() == 6
    assert {day for day, _ in seed_annual.THIRTEENTH_BATCH} == {
        "02-11", "05-21", "09-08", "10-12", "10-14", "10-21",
    }
    for (day, slug), item in seed_annual.THIRTEENTH_BATCH.items():
        if previous >= 651:
            assert before["days"][day].count(item) == 1
            continue
        assert len(before["days"][day]) == (2 if day in {"09-08", "10-12"} else 1)
        assert not before["agenda"].get(day)
        assert all(row["title"] != item["title"] for row in before["days"][day])
        assert item["refs"] and all(url.startswith("https://") for url in item["refs"])
        assert Article.objects.filter(seed=f"chronicle/1967-{day}/{slug}").count() == 1
        if day in {"09-08", "10-12"}:
            series = "1000" if day == "09-08" else "643"
            assert item["refs"] == [f"https://pepines.iib.unam.mx/serie/{series}"]
            assert "lleva fecha" in item["body"]
            assert "circulación comprobada" in item["credit"]
        before["days"][day].append(item)
    assert Article.objects.filter(seed="chronicle/1967-10-12").count() == 1
    assert Review.objects.filter(note="Historical chronicles XIV").count() == 8
    assert {day for day, _ in seed_annual.FOURTEENTH_BATCH} == {
        "03-18", "03-21", "03-25", "03-26", "04-19", "07-23", "08-27", "09-23",
    }
    for (day, slug), item in seed_annual.FOURTEENTH_BATCH.items():
        rows = before["days"][day]
        if previous >= 659:
            assert rows.count(item) == 1
            continue
        assert sum(r["section"] not in ("Diario Oficial", "Publicación oficial", "Semblanza reconstruida")
                   and not any("dof.gob.mx" in u for u in r["refs"]) for r in rows) == 1
        assert all(row["title"] != item["title"] for row in rows)
        assert item["refs"] and all(url.startswith("https://") for url in item["refs"])
        assert any("dof.gob.mx" in u for u in item["refs"]) == (day == "03-21")
        assert Article.objects.filter(seed=f"chronicle/1967-{day}/{slug}").count() == 1
        rows.append(item)
    assert Review.objects.filter(note="Historical chronicles XV").count() == 5
    assert {day for day, _ in seed_annual.FIFTEENTH_BATCH} == {
        "03-01", "07-06", "07-22", "10-28", "12-19",
    }
    for (day, slug), item in seed_annual.FIFTEENTH_BATCH.items():
        rows = before["days"][day]
        if previous >= 664:
            assert rows.count(item) == 1
            continue
        assert sum(r["section"] not in ("Diario Oficial", "Publicación oficial", "Semblanza reconstruida")
                   and not any("dof.gob.mx" in u for u in r["refs"]) for r in rows) == 1
        assert all(row["title"] != item["title"] for row in rows)
        assert item["refs"] and all(url.startswith("https://") for url in item["refs"])
        assert Article.objects.filter(seed=f"chronicle/1967-{day}/{slug}").count() == 1
        rows.append(item)
    assert Review.objects.filter(note="Historical chronicles XVI").count() == 10
    assert {day for day, _ in seed_annual.SIXTEENTH_BATCH} == {
        "01-05", "07-04", "07-31", "08-12", "08-13",
        "10-01", "10-07", "11-07", "11-23", "12-01",
    }
    assert Review.objects.filter(note="Historical chronicles XVII").count() == 12
    assert {day for day, _ in seed_annual.SEVENTEENTH_BATCH} == {
        "01-17", "02-24", "05-11", "05-28", "08-06", "08-15",
        "08-22", "09-02", "09-19", "10-11", "11-28", "11-30",
    }
    assert Review.objects.filter(note="Historical chronicles XVIII").count() == 11
    assert {day for day, _ in seed_annual.EIGHTEENTH_BATCH} == set(
        "01-12 02-17 03-14 04-07 07-01 07-15 08-11 09-25 11-06 11-19 12-18".split()
    )
    assert Review.objects.filter(note="Historical chronicles XIX").count() == 10
    assert {day for day, _ in seed_annual.NINETEENTH_BATCH} == set(
        "02-28 03-06 06-25 08-14 09-15 09-30 10-08 11-12 12-04 12-17".split()
    )
    assert Review.objects.filter(note="Historical chronicles XX").count() == 10
    assert {day for day, _ in seed_annual.TWENTIETH_BATCH} == set(
        "02-01 04-09 04-23 06-26 07-09 08-26 08-29 09-27 11-01 12-29".split()
    )
    assert Review.objects.filter(note="Historical chronicles XXI").count() == 10
    assert {day for day, _ in seed_annual.TWENTY_FIRST_BATCH} == set(
        "01-13 01-28 02-21 04-01 04-02 04-30 05-16 06-13 08-18 10-06".split()
    )
    assert Review.objects.filter(note="Historical chronicles XXII").count() == 13
    assert {day for day, _ in seed_annual.TWENTY_SECOND_BATCH} == set(
        "01-20 02-16 03-15 04-04 05-03 05-06 05-15 06-15 08-19 09-06 10-31 11-29 12-12".split()
    )
    assert Review.objects.filter(note="Historical chronicles XXIII").count() == 18
    assert {day for day, _ in seed_annual.TWENTY_THIRD_BATCH} == set(
        "01-07 01-22 02-26 04-06 05-08 05-19 05-22 05-24 07-16 "
        "07-20 08-23 10-09 10-29 11-14 11-21 11-26 12-24 12-26".split()
    )
    assert Review.objects.filter(note="Historical chronicles XXIV").count() == 14
    assert {day for day, _ in seed_annual.TWENTY_FOURTH_BATCH} == set(
        "02-03 03-05 05-17 05-26 06-21 09-04 09-24 "
        "10-23 10-24 12-11 12-16 12-22 12-23 12-30".split()
    )
    assert Review.objects.filter(note="Historical chronicles XXV").count() == 12
    assert {day for day, _ in seed_annual.TWENTY_FIFTH_BATCH} == set(
        "02-07 02-22 02-25 03-24 06-10 07-21 "
        "07-26 08-31 09-14 09-17 10-25 11-08".split()
    )
    assert Review.objects.filter(note="Historical chronicles XXVI").count() == 1
    assert Review.objects.filter(note="Historical chronicles XXVII").count() == 22
    assert {day for day, _ in seed_annual.TWENTY_SEVENTH_BATCH} == set(
        "01-03 03-08 03-13 03-22 04-08 04-20 05-20 06-03 06-08 07-08 09-01 "
        "09-12 09-13 09-26 10-05 10-16 11-15 12-06 12-07 12-14 12-20 12-28".split()
    )
    assert Review.objects.filter(note="Historical chronicles XXVIII").count() == 17
    assert {day for day, _ in seed_annual.TWENTY_EIGHTH_BATCH} == set(
        "02-13 02-18 02-20 03-21 04-05 04-27 05-09 05-31 06-11 "
        "06-17 06-24 08-08 08-16 08-21 09-11 11-11 11-18".split()
    )
    assert Review.objects.filter(note="Historical chronicles XXIX").count() == 20
    assert {day for day, _ in seed_annual.TWENTY_NINTH_BATCH} == set(
        "01-04 01-19 01-23 03-11 03-16 03-23 04-18 04-26 05-10 06-01 "
        "07-10 07-19 09-21 10-02 10-03 11-02 11-13 11-27 12-13 12-27".split()
    )
    pending = {}
    for threshold, batch in (
        (674, seed_annual.SIXTEENTH_BATCH),
        (686, seed_annual.SEVENTEENTH_BATCH),
        (697, seed_annual.EIGHTEENTH_BATCH),
        (707, seed_annual.NINETEENTH_BATCH),
        (717, seed_annual.TWENTIETH_BATCH),
        (727, seed_annual.TWENTY_FIRST_BATCH),
        (740, seed_annual.TWENTY_SECOND_BATCH),
        (758, seed_annual.TWENTY_THIRD_BATCH),
        (772, seed_annual.TWENTY_FOURTH_BATCH),
        (784, seed_annual.TWENTY_FIFTH_BATCH),
        (785, seed_annual.TWENTY_SIXTH_BATCH),
        (807, seed_annual.TWENTY_SEVENTH_BATCH),
    ):
        if previous < threshold:
            pending.update(batch)
        else:
            for (day, _), item in batch.items():
                assert before["days"][day].count(item) == 1
    for (day, slug), item in (pending | seed_annual.TWENTY_EIGHTH_BATCH | seed_annual.TWENTY_NINTH_BATCH).items():
        rows = before["days"][day]
        assert sum(r["section"] not in ("Diario Oficial", "Publicación oficial", "Semblanza reconstruida")
                   and not any("dof.gob.mx" in u for u in r["refs"]) for r in rows) == 1
        assert all(row["title"] != item["title"] for row in rows)
        assert item["refs"] and all(url.startswith("https://") for url in item["refs"])
        assert Article.objects.filter(seed=f"chronicle/1967-{day}/{slug}").count() == 1
        rows.append(item)
    for (day, _), item in (seed_annual.THIRTIETH_BATCH | seed_annual.THIRTY_FIRST_BATCH | seed_annual.THIRTY_SECOND_BATCH | seed_annual.THIRTY_THIRD_BATCH | seed_annual.THIRTY_FOURTH_BATCH | seed_annual.THIRTY_FIFTH_BATCH | seed_annual.THIRTY_SIXTH_BATCH | seed_annual.THIRTY_SEVENTH_BATCH | seed_annual.THIRTY_EIGHTH_BATCH | seed_annual.THIRTY_NINTH_BATCH).items():
        before["days"][day].append(item)
    assert edition() == before


@pytest.mark.django_db
def test_tlatelolco_upgrades_only_the_two_intact_printings(monkeypatch):
    from apps.annual import tlatelolco
    from apps.annual.models import Revision

    with monkeypatch.context() as prior:
        prior.setattr(tlatelolco, "EXPANSIONS", {})
        call_command("seed_annual")
    before = edition()
    assert Revision.objects.count() == 1513
    call_command("seed_annual")
    call_command("seed_annual")
    after = edition()
    assert Revision.objects.count() == 1515
    for key, document in (("02-12", "COPREDAL/S/Inf.52"), ("02-14", "9068")):
        seed = f"862/1967-{key}/0"
        first, second = Revision.objects.filter(article__seed=seed).order_by("number")
        old = before["days"][key][0]
        assert first.body == old["body"] and first.provenance == seed
        assert list(first.citation_set.order_by("pk").values_list("source__url", flat=True)) == old["refs"]
        new = after["days"][key][0]
        assert first.title == second.title == new["title"]
        assert new["refs"] == old["refs"] + tlatelolco.EXPANSIONS[seed]["refs"]
        assert document in new["credit"] and "1968" not in new["body"]
        assert second.body == new["body"] != old["body"]
        assert second.article.version == second.article.published == 2
        before["days"][key][0] = new
    assert before == after


@pytest.mark.django_db
def test_xxxix_preserves_the_archive_and_caps_daily_additions(monkeypatch):
    from collections import Counter

    from apps.annual.management.commands import seed_annual
    from apps.annual.models import Citation, Revision

    def coverage(days):
        return Counter({
            day: sum(row["section"] not in ("Semblanza reconstruida", "Diario Oficial", "Publicación oficial")
                     and not any("dof.gob.mx" in url for url in row["refs"]) for row in stories)
            for day, stories in days.items()
        })

    with monkeypatch.context() as prior:
        prior.setattr(seed_annual, "THIRTY_NINTH_BATCH", {})
        call_command("seed_annual")
    snapshot = edition()
    counts = coverage(snapshot["days"])
    assert len(counts) == 365 and sum(max(0, 4 - n) for n in counts.values()) == 134
    rows = {model: list(model.objects.order_by("pk").values_list())
            for model in (Article, Revision, Review, Citation)}
    assert len(rows[Article]) == 1437 and len(rows[Revision]) == 1446
    batch = seed_annual.THIRTY_NINTH_BATCH
    assert len(batch) == 69 and len({day for day, _ in batch}) == 69
    titles = {item["title"] for group in snapshot["days"].values() for item in group}
    for (day, _), item in batch.items():
        assert counts[day] == 3 and item["title"] not in titles
        assert item["refs"] and all(url.startswith("https://") for url in item["refs"])
        assert f"{day[3:]}/{day[:2]}/1967" in item["credit"]
        titles.add(item["title"])
        counts[day] += 1
        snapshot["days"][day].append(item)
    for _ in range(2):
        call_command("seed_annual")
        assert Article.objects.count() == 1506 and Revision.objects.count() == 1515
        assert Review.objects.filter(note="Historical chronicles XXXIX").count() == 69
        for model, saved in rows.items():
            assert list(model.objects.order_by("pk").values_list()[:len(saved)]) == saved
        after = edition()
        assert after == snapshot and coverage(after["days"]) == counts
        assert Counter(counts.values()) == {3: 65, 4: 300}
        assert sum(max(0, 4 - n) for n in counts.values()) == 65


@pytest.mark.django_db
def test_xxxviii_preserves_the_archive_and_caps_daily_additions(monkeypatch):
    from collections import Counter

    from apps.annual.management.commands import seed_annual
    from apps.annual.models import Citation, Revision

    def coverage(days):
        return Counter({
            day: sum(row["section"] not in ("Semblanza reconstruida", "Diario Oficial", "Publicación oficial")
                     and not any("dof.gob.mx" in url for url in row["refs"]) for row in stories)
            for day, stories in days.items()
        })

    monkeypatch.setattr(seed_annual, "THIRTY_NINTH_BATCH", {})
    with monkeypatch.context() as prior:
        prior.setattr(seed_annual, "THIRTY_EIGHTH_BATCH", {})
        call_command("seed_annual")
    snapshot = edition()
    counts = coverage(snapshot["days"])
    assert len(counts) == 365 and sum(max(0, 4 - n) for n in counts.values()) == 234
    rows = {model: list(model.objects.order_by("pk").values_list())
            for model in (Article, Revision, Review, Citation)}
    assert len(rows[Article]) == 1337 and len(rows[Revision]) == 1346
    batch = seed_annual.THIRTY_EIGHTH_BATCH
    assert len(batch) == 100 and len({day for day, _ in batch}) == 100
    titles = {item["title"] for group in snapshot["days"].values() for item in group}
    for (day, _), item in batch.items():
        assert counts[day] == 3 and item["title"] not in titles
        assert item["refs"] and all(url.startswith("https://") for url in item["refs"])
        assert f"{day[3:]}/{day[:2]}/1967" in item["credit"]
        titles.add(item["title"])
        counts[day] += 1
        snapshot["days"][day].append(item)
    for _ in range(2):
        call_command("seed_annual")
        assert Article.objects.count() == 1437 and Revision.objects.count() == 1446
        assert Review.objects.filter(note="Historical chronicles XXXVIII").count() == 100
        for model, saved in rows.items():
            assert list(model.objects.order_by("pk").values_list()[:len(saved)]) == saved
        after = edition()
        assert after == snapshot and coverage(after["days"]) == counts
        assert Counter(counts.values()) == {3: 134, 4: 231}
        assert sum(max(0, 4 - n) for n in counts.values()) == 134


@pytest.mark.django_db
def test_xxxvii_preserves_the_archive_and_caps_daily_additions(monkeypatch):
    from collections import Counter

    from apps.annual.management.commands import seed_annual
    from apps.annual.models import Citation, Revision

    def coverage(days):
        return Counter({
            day: sum(row["section"] not in ("Semblanza reconstruida", "Diario Oficial", "Publicación oficial")
                     and not any("dof.gob.mx" in url for url in row["refs"]) for row in stories)
            for day, stories in days.items()
        })

    monkeypatch.setattr(seed_annual, "THIRTY_NINTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_EIGHTH_BATCH", {})
    with monkeypatch.context() as prior:
        prior.setattr(seed_annual, "THIRTY_SEVENTH_BATCH", {})
        call_command("seed_annual")
    snapshot = edition()
    counts = coverage(snapshot["days"])
    assert len(counts) == 365 and sum(max(0, 4 - n) for n in counts.values()) == 324
    rows = {model: list(model.objects.order_by("pk").values_list())
            for model in (Article, Revision, Review, Citation)}
    assert len(rows[Article]) == 1247 and len(rows[Revision]) == 1256
    batch = seed_annual.THIRTY_SEVENTH_BATCH
    assert len(batch) == 90 and len({day for day, _ in batch}) == 80
    titles = {item["title"] for group in snapshot["days"].values() for item in group}
    for (day, _), item in batch.items():
        assert counts[day] < 4 and item["title"] not in titles
        assert item["refs"] and all(url.startswith("https://") for url in item["refs"])
        assert f"{day[3:]}/{day[:2]}/1967" in item["credit"]
        titles.add(item["title"])
        counts[day] += 1
        snapshot["days"][day].append(item)
    for _ in range(2):
        call_command("seed_annual")
        assert Article.objects.count() == 1337 and Revision.objects.count() == 1346
        assert Review.objects.filter(note="Historical chronicles XXXVII").count() == 90
        for model, saved in rows.items():
            assert list(model.objects.order_by("pk").values_list()[:len(saved)]) == saved
        after = edition()
        assert after == snapshot and coverage(after["days"]) == counts
        assert Counter(counts.values()) == {3: 234, 4: 131}
        assert sum(max(0, 4 - n) for n in counts.values()) == 234


@pytest.mark.django_db
def test_xxxvi_preserves_the_archive_and_caps_daily_additions(monkeypatch):
    from collections import Counter

    from apps.annual.management.commands import seed_annual
    from apps.annual.models import Citation, Revision

    def coverage(days):
        return Counter({
            day: sum(row["section"] not in ("Semblanza reconstruida", "Diario Oficial", "Publicación oficial")
                     and not any("dof.gob.mx" in url for url in row["refs"]) for row in stories)
            for day, stories in days.items()
        })

    monkeypatch.setattr(seed_annual, "THIRTY_NINTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_EIGHTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SEVENTH_BATCH", {})
    with monkeypatch.context() as prior:
        prior.setattr(seed_annual, "THIRTY_SIXTH_BATCH", {})
        call_command("seed_annual")
    snapshot = edition()
    counts = coverage(snapshot["days"])
    assert len(counts) == 365 and sum(max(0, 4 - n) for n in counts.values()) == 388
    rows = {model: list(model.objects.order_by("pk").values_list())
            for model in (Article, Revision, Review, Citation)}
    assert len(rows[Article]) == 1183 and len(rows[Revision]) == 1192
    batch = seed_annual.THIRTY_SIXTH_BATCH
    assert len(batch) == 64 and len({day for day, _ in batch}) == 59
    titles = {item["title"] for group in snapshot["days"].values() for item in group}
    for (day, _), item in batch.items():
        assert counts[day] < 4 and item["title"] not in titles
        assert item["refs"] and all(url.startswith("https://") for url in item["refs"])
        assert f"{day[3:]}/{day[:2]}/1967" in item["credit"]
        titles.add(item["title"])
        counts[day] += 1
        snapshot["days"][day].append(item)
    for _ in range(2):
        call_command("seed_annual")
        assert Article.objects.count() == 1247 and Revision.objects.count() == 1256
        assert Review.objects.filter(note="Historical chronicles XXXVI").count() == 64
        for model, saved in rows.items():
            assert list(model.objects.order_by("pk").values_list()[:len(saved)]) == saved
        after = edition()
        assert after == snapshot and coverage(after["days"]) == counts
        assert Counter(counts.values()) == {2: 60, 3: 204, 4: 101}
        assert sum(max(0, 4 - n) for n in counts.values()) == 324


@pytest.mark.django_db
def test_xxxv_preserves_the_archive_and_caps_daily_additions(monkeypatch):
    from collections import Counter

    from apps.annual.management.commands import seed_annual
    from apps.annual.models import Citation, Revision

    def coverage(days):
        return Counter({
            day: sum(row["section"] not in ("Semblanza reconstruida", "Diario Oficial", "Publicación oficial")
                     and not any("dof.gob.mx" in url for url in row["refs"]) for row in stories)
            for day, stories in days.items()
        })

    monkeypatch.setattr(seed_annual, "THIRTY_NINTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_EIGHTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SEVENTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SIXTH_BATCH", {})
    with monkeypatch.context() as prior:
        prior.setattr(seed_annual, "THIRTY_FIFTH_BATCH", {})
        call_command("seed_annual")
    snapshot = edition()
    counts = coverage(snapshot["days"])
    assert len(counts) == 365 and sum(max(0, 4 - n) for n in counts.values()) == 468
    rows = {model: list(model.objects.order_by("pk").values_list())
            for model in (Article, Revision, Review, Citation)}
    assert len(rows[Article]) == 1103 and len(rows[Revision]) == 1112
    batch = seed_annual.THIRTY_FIFTH_BATCH
    assert len(batch) == 80 and len({day for day, _ in batch}) == 73
    titles = {item["title"] for group in snapshot["days"].values() for item in group}
    for (day, _), item in batch.items():
        assert counts[day] < 4 and item["title"] not in titles
        assert item["refs"] and all(url.startswith("https://") for url in item["refs"])
        assert f"{day[3:]}/{day[:2]}/1967" in item["credit"]
        titles.add(item["title"])
        counts[day] += 1
        snapshot["days"][day].append(item)
    for _ in range(2):
        call_command("seed_annual")
        assert Article.objects.count() == 1183 and Revision.objects.count() == 1192
        assert Review.objects.filter(note="Historical chronicles XXXV").count() == 80
        for model, saved in rows.items():
            assert list(model.objects.order_by("pk").values_list()[:len(saved)]) == saved
        after = edition()
        assert after == snapshot and coverage(after["days"]) == counts
        assert Counter(counts.values()) == {2: 104, 3: 180, 4: 81}
        assert sum(max(0, 4 - n) for n in counts.values()) == 388


@pytest.mark.django_db
def test_xxxiv_preserves_the_archive_and_caps_daily_additions(monkeypatch):
    from collections import Counter

    from apps.annual.management.commands import seed_annual
    from apps.annual.models import Citation, Revision

    def coverage(days):
        return Counter({
            day: sum(row["section"] not in ("Semblanza reconstruida", "Diario Oficial", "Publicación oficial")
                     and not any("dof.gob.mx" in url for url in row["refs"]) for row in stories)
            for day, stories in days.items()
        })

    monkeypatch.setattr(seed_annual, "THIRTY_NINTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_EIGHTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SEVENTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SIXTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_FIFTH_BATCH", {})
    with monkeypatch.context() as prior:
        prior.setattr(seed_annual, "THIRTY_FOURTH_BATCH", {})
        call_command("seed_annual")
    snapshot = edition()
    counts = coverage(snapshot["days"])
    assert len(counts) == 365 and sum(max(0, 4 - n) for n in counts.values()) == 558
    rows = {model: list(model.objects.order_by("pk").values_list())
            for model in (Article, Revision, Review, Citation)}
    assert len(rows[Article]) == 1013 and len(rows[Revision]) == 1022
    batch = seed_annual.THIRTY_FOURTH_BATCH
    assert len(batch) == 90 and len({day for day, _ in batch}) == 80
    titles = {item["title"] for group in snapshot["days"].values() for item in group}
    for (day, _), item in batch.items():
        assert counts[day] < 4 and item["title"] not in titles
        assert item["refs"] and all(url.startswith("https://") for url in item["refs"])
        assert f"{day[3:]}/{day[:2]}/1967" in item["credit"]
        titles.add(item["title"])
        counts[day] += 1
        snapshot["days"][day].append(item)
    for _ in range(2):
        call_command("seed_annual")
        assert Article.objects.count() == 1103 and Revision.objects.count() == 1112
        assert Review.objects.filter(note="Historical chronicles XXXIV").count() == 90
        for model, saved in rows.items():
            assert list(model.objects.order_by("pk").values_list()[:len(saved)]) == saved
        after = edition()
        assert after == snapshot and coverage(after["days"]) == counts
        assert Counter(counts.values()) == {2: 157, 3: 154, 4: 54}
        assert sum(max(0, 4 - n) for n in counts.values()) == 468


@pytest.mark.django_db
def test_xxxiii_preserves_the_archive_and_caps_daily_additions(monkeypatch):
    from collections import Counter

    from apps.annual.management.commands import seed_annual
    from apps.annual.models import Citation, Revision

    def coverage(days):
        return Counter({
            day: sum(row["section"] not in ("Semblanza reconstruida", "Diario Oficial", "Publicación oficial")
                     and not any("dof.gob.mx" in url for url in row["refs"]) for row in stories)
            for day, stories in days.items()
        })

    monkeypatch.setattr(seed_annual, "THIRTY_NINTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_EIGHTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SEVENTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SIXTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_FIFTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_FOURTH_BATCH", {})
    with monkeypatch.context() as prior:
        prior.setattr(seed_annual, "THIRTY_THIRD_BATCH", {})
        call_command("seed_annual")
    snapshot = edition()
    counts = coverage(snapshot["days"])
    assert len(counts) == 365 and sum(max(0, 4 - n) for n in counts.values()) == 622
    rows = {model: list(model.objects.order_by("pk").values_list())
            for model in (Article, Revision, Review, Citation)}
    assert len(rows[Article]) == 949 and len(rows[Revision]) == 958
    batch = seed_annual.THIRTY_THIRD_BATCH
    assert len(batch) == 64 and len({day for day, _ in batch}) == 62
    titles = {item["title"] for group in snapshot["days"].values() for item in group}
    for (day, _), item in batch.items():
        assert counts[day] < 4 and item["title"] not in titles
        assert item["refs"] and all(url.startswith("https://") for url in item["refs"])
        assert f"{day[3:]}/{day[:2]}/1967" in item["credit"]
        titles.add(item["title"])
        counts[day] += 1
        snapshot["days"][day].append(item)
    for _ in range(2):
        call_command("seed_annual")
        assert Article.objects.count() == 1013 and Revision.objects.count() == 1022
        assert Review.objects.filter(note="Historical chronicles XXXIII").count() == 64
        for model, saved in rows.items():
            assert list(model.objects.order_by("pk").values_list()[:len(saved)]) == saved
        after = edition()
        assert after == snapshot and coverage(after["days"]) == counts
        assert Counter(counts.values()) == {2: 222, 3: 114, 4: 29}
        assert sum(max(0, 4 - n) for n in counts.values()) == 558


@pytest.mark.django_db
def test_xxxii_preserves_the_archive_and_caps_daily_additions(monkeypatch):
    from collections import Counter

    from apps.annual.management.commands import seed_annual
    from apps.annual.models import Citation, Revision

    def coverage(days):
        return Counter({
            day: sum(row["section"] not in ("Semblanza reconstruida", "Diario Oficial", "Publicación oficial")
                     and not any("dof.gob.mx" in url for url in row["refs"]) for row in stories)
            for day, stories in days.items()
        })

    monkeypatch.setattr(seed_annual, "THIRTY_NINTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_EIGHTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SEVENTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SIXTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_FIFTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_FOURTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_THIRD_BATCH", {})
    with monkeypatch.context() as prior:
        prior.setattr(seed_annual, "THIRTY_SECOND_BATCH", {})
        call_command("seed_annual")
    snapshot = edition()
    counts = coverage(snapshot["days"])
    assert len(counts) == 365 and sum(max(0, 4 - n) for n in counts.values()) == 672
    rows = {model: list(model.objects.order_by("pk").values_list())
            for model in (Article, Revision, Review, Citation)}
    assert len(rows[Article]) == 899 and len(rows[Revision]) == 908
    batch = seed_annual.THIRTY_SECOND_BATCH
    assert len(batch) == 50 and len({day for day, _ in batch}) == 48
    titles = {item["title"] for group in snapshot["days"].values() for item in group}
    for (day, _), item in batch.items():
        assert counts[day] < 4 and item["title"] not in titles
        assert item["refs"] and all(url.startswith("https://") for url in item["refs"])
        assert f"{day[3:]}/{day[:2]}/1967" in item["credit"]
        titles.add(item["title"])
        counts[day] += 1
        snapshot["days"][day].append(item)
    for _ in range(2):
        call_command("seed_annual")
        assert Article.objects.count() == 949 and Revision.objects.count() == 958
        assert Review.objects.filter(note="Historical chronicles XXXII").count() == 50
        for model, saved in rows.items():
            assert list(model.objects.order_by("pk").values_list()[:len(saved)]) == saved
        after = edition()
        assert after == snapshot and coverage(after["days"]) == counts
        assert Counter(counts.values()) == {2: 277, 3: 68, 4: 20}
        assert sum(max(0, 4 - n) for n in counts.values()) == 622


@pytest.mark.django_db
def test_xxxi_preserves_the_archive_and_caps_daily_additions(monkeypatch):
    from collections import Counter

    from apps.annual.management.commands import seed_annual
    from apps.annual.models import Citation, Revision

    def coverage(days):
        return Counter({
            day: sum(row["section"] not in ("Semblanza reconstruida", "Diario Oficial", "Publicación oficial")
                     and not any("dof.gob.mx" in url for url in row["refs"]) for row in stories)
            for day, stories in days.items()
        })

    monkeypatch.setattr(seed_annual, "THIRTY_NINTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_EIGHTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SEVENTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SIXTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_FIFTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_FOURTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_THIRD_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SECOND_BATCH", {})
    with monkeypatch.context() as prior:
        prior.setattr(seed_annual, "THIRTY_FIRST_BATCH", {})
        call_command("seed_annual")
    snapshot = edition()
    counts = coverage(snapshot["days"])
    assert len(counts) == 365 and sum(max(0, 4 - n) for n in counts.values()) == 702
    rows = {model: list(model.objects.order_by("pk").values_list())
            for model in (Article, Revision, Review, Citation)}
    assert len(rows[Article]) == 869 and len(rows[Revision]) == 878
    batch = seed_annual.THIRTY_FIRST_BATCH
    assert len(batch) == 30 and len({day for day, _ in batch}) == 29
    titles = {item["title"] for group in snapshot["days"].values() for item in group}
    for (day, _), item in batch.items():
        assert counts[day] < 4 and item["title"] not in titles
        assert item["refs"] and all(url.startswith("https://") for url in item["refs"])
        assert f"{day[3:]}/{day[:2]}/1967" in item["credit"]
        titles.add(item["title"])
        counts[day] += 1
        snapshot["days"][day].append(item)
    for _ in range(2):
        call_command("seed_annual")
        assert Article.objects.count() == 899 and Revision.objects.count() == 908
        assert Review.objects.filter(note="Historical chronicles XXXI").count() == 30
        for model, saved in rows.items():
            assert list(model.objects.order_by("pk").values_list()[:len(saved)]) == saved
        after = edition()
        assert after == snapshot and coverage(after["days"]) == counts
        assert Counter(counts.values()) == {2: 322, 3: 28, 4: 15}
        assert sum(max(0, 4 - n) for n in counts.values()) == 672


@pytest.mark.django_db
def test_xxx_adds_only_dated_chronicles_to_undercovered_editions(monkeypatch):
    from apps.annual.management.commands import seed_annual
    from apps.annual.models import Citation, Revision

    def counts(data):
        return {
            day: sum(row["section"] not in ("Semblanza reconstruida", "Diario Oficial", "Publicación oficial")
                     and not any("dof.gob.mx" in url for url in row["refs"]) for row in stories)
            for day, stories in data["days"].items()
        }

    monkeypatch.setattr(seed_annual, "THIRTY_NINTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_EIGHTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SEVENTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SIXTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_FIFTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_FOURTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_THIRD_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SECOND_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_FIRST_BATCH", {})
    with monkeypatch.context() as prior:
        prior.setattr(seed_annual, "THIRTIETH_BATCH", {})
        call_command("seed_annual")
    before = edition()
    original = counts(before)
    assert len(original) == 365
    assert sum(max(0, 4 - n) for n in original.values()) == 727
    rows = {model: list(model.objects.order_by("pk").values_list())
            for model in (Article, Revision, Review, Citation)}
    assert len(rows[Article]) == 844 and len(rows[Revision]) == 853
    batch = seed_annual.THIRTIETH_BATCH
    assert len(batch) == len({day for day, _ in batch}) == len({r["title"] for r in batch.values()}) == 25
    titles = {row["title"] for items in before["days"].values() for row in items}
    for (day, _), story in batch.items():
        assert original[day] == 2 and story["title"] not in titles
        assert story["refs"] and all(url.startswith("https://") for url in story["refs"])
        assert f"{day[3:]}/{day[:2]}/1967" in story["credit"]
        before["days"][day].append(story)
    for _ in range(2):
        call_command("seed_annual")
        assert Article.objects.count() == 869 and Revision.objects.count() == 878
        assert Review.objects.filter(note="Historical chronicles XXX").count() == 25
        for model, saved in rows.items():
            assert list(model.objects.order_by("pk").values_list()[:len(saved)]) == saved
        after = edition()
        assert after == before
        assert sum(max(0, 4 - n) for n in counts(after).values()) == 702


@pytest.mark.django_db
def test_xxix_preserves_the_complete_post_tlatelolco_archive(monkeypatch):
    from apps.annual.management.commands import seed_annual
    from apps.annual.models import Citation, Revision

    # Reproduce the historical upgrade before XXX.
    monkeypatch.setattr(seed_annual, "THIRTY_NINTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_EIGHTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SEVENTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SIXTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_FIFTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_FOURTH_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_THIRD_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_SECOND_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTY_FIRST_BATCH", {})
    monkeypatch.setattr(seed_annual, "THIRTIETH_BATCH", {})
    with monkeypatch.context() as prior:
        prior.setattr(seed_annual, "TWENTY_NINTH_BATCH", {})
        call_command("seed_annual")
    before = edition()
    assert Article.objects.count() == 824 and Revision.objects.count() == 833
    rows = {model: list(model.objects.order_by("pk").values_list())
            for model in (Article, Revision, Review, Citation)}
    for _ in range(2):
        call_command("seed_annual")
        assert Article.objects.count() == 844 and Revision.objects.count() == 853
        for model, original in rows.items():
            assert list(model.objects.order_by("pk").values_list()[:len(original)]) == original
    for (day, _), story in seed_annual.TWENTY_NINTH_BATCH.items():
        before["days"][day].append(story)
    assert edition() == before


@pytest.mark.django_db
def test_polarity_import(monkeypatch):
    from apps.annual.management.commands import seed_annual

    key, row = next(iter(seed_annual.TWENTY_NINTH_BATCH.items()))
    patch = {**row, "polarity": "unknown"}
    monkeypatch.setitem(seed_annual.TWENTY_NINTH_BATCH, key, patch)
    with pytest.raises(ValueError, match="Invalid polarity"):
        seed_annual.seed()
    assert not Article.objects.exists()
    patch["polarity"] = "velo"
    fallback = edition()
    seed_annual.seed()
    assert edition() == fallback
    assert any(item.get("polarity") == "velo" for item in fallback["days"][key[0]])
