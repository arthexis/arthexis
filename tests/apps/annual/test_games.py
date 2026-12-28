import pytest
from django.core.management import call_command

from apps.annual.feed import edition
from apps.annual.models import Article, Review, Revision


@pytest.mark.django_db
def test_game_review_dates_and_replay():
    call_command("seed_annual")
    before = edition()
    call_command("seed_games")
    call_command("seed_games")
    assert edition() == before
    rows = Revision.objects.filter(article__seed__startswith="games67/")
    assert rows.count() == 11
    for row in rows:
        assert row.article.campaign_id is None
        assert row.citation_set.get().source.url.startswith("https://")
        Review.objects.create(revision=row, note="Test only")
    Article.objects.filter(seed__startswith="games67/").update(published=1)
    call_command("seed_games")
    reviews = {
        key: r
        for key, items in edition()["days"].items()
        for r in items
        if r["section"] == "Juegos y pasatiempos"
    }
    assert len(reviews) == 11
    assert "42 años" in reviews["10-31"]["body"]
    assert reviews["03-01"]["place"] == "México"
