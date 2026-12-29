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
    assert Article.objects.count() == 550
    assert Review.objects.count() == 557
    assert Listing.objects.count() == 60
    expected = json.loads(resources.files("arthexis").joinpath("annual.json").read_text())
    with django_assert_num_queries(3):
        actual = edition()
    assert actual == fallback
    assert actual["agenda"] == expected["agenda"]
    added = []
    for day, original in expected["days"].items():
        assert actual["days"][day][:len(original)] == original
        added.extend(actual["days"][day][len(original):])
    assert len(added) == 87
    assert all(row["refs"] and row["credit"].startswith("Síntesis de Arthexis") for row in added)
    assert sum(row["section"] == "Semblanza reconstruida" for row in added) == 1
    assert len(actual["days"]["01-19"][-1]["refs"]) == 2
    assert "Diana Baca" in actual["days"]["11-24"][-1]["credit"]
    assert "1966-11-04" in actual["days"]["11-07"][-1]["credit"]


@pytest.mark.django_db
def test_chronicles_preserve_all_earlier_copy_and_citations():
    from apps.annual.chronicles import ADDITIONS, expanded
    from apps.annual.selection import selection

    call_command("seed_annual")
    days = edition()["days"]
    originals = selection()
    updates = expanded()
    assert len(updates) == 7 and len(ADDITIONS) == 53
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
        original, addition = days[key]
        assert original["section"] in ("Diario Oficial", "Publicación oficial")
        assert addition == ADDITIONS[key]
        assert "1967" in addition["credit"]
        assert all(url.startswith("https://") for url in addition["refs"])
    counts = [sum(r["section"] not in ("Semblanza reconstruida", "Diario Oficial", "Publicación oficial")
                  and not any("dof.gob.mx" in url for url in r["refs"]) for r in items)
              for items in days.values()]
    assert counts.count(0) == 0
    assert sum(max(0, 2 - count) for count in counts) == 290


@pytest.mark.django_db
def test_replay_leaves_unpublished_edits_alone(monkeypatch):
    from apps.annual.management.commands import seed_annual
    from apps.annual.models import Revision

    with monkeypatch.context() as initial:
        initial.setattr(seed_annual, "expanded", lambda: {})
        initial.setattr(seed_annual, "ADDITIONS", {})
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
    assert edition()["days"]["01-02"][-1]["body"] == first.body
    assert Article.objects.filter(version=2, published=2).count() == 6


@pytest.mark.django_db
@pytest.mark.parametrize("previous", [509, 525, 542])
def test_batch_upgrade_preserves_existing_stories(monkeypatch, previous):
    from apps.annual.chronicles import FIRST_BATCH, FOURTH_BATCH, SECOND_BATCH, THIRD_BATCH
    from apps.annual.management.commands import seed_annual

    assert FIRST_BATCH.keys().isdisjoint(SECOND_BATCH)
    prior = FIRST_BATCH | SECOND_BATCH
    assert prior.keys().isdisjoint(THIRD_BATCH)
    through_third = prior | THIRD_BATCH
    assert through_third.keys().isdisjoint(FOURTH_BATCH)
    with monkeypatch.context() as patch:
        patch.setattr(seed_annual, "ADDITIONS", {509: FIRST_BATCH, 525: prior, 542: through_third}[previous])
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
    pending = FOURTH_BATCH if previous == 542 else THIRD_BATCH | FOURTH_BATCH
    for date_key, item in pending.items():
        others = [r for r in before["days"][date_key]
                  if r["section"] not in ("Diario Oficial", "Publicación oficial", "Semblanza reconstruida")
                  and not any("dof.gob.mx" in u for u in r["refs"])]
        assert len(others) == 1 and item["title"] != others[0]["title"]
        if date_key in FOURTH_BATCH and date_key < "06-01":
            assert f"El Norte, Monterrey, 1967-{date_key}" in item["credit"]
            assert "Referencia indirecta" in item["credit"]
            assert "Firma periodística sin verificar" in item["credit"]
        else:
            assert "Reconstrucción del " in item["credit"] and "1967" in item["credit"]
        assert all(u.startswith("https://") for u in item["refs"])
        before["days"][date_key].append(item)
    assert edition() == before
