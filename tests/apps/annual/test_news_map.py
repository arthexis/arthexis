import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction

from apps.annual.feed import edition
from apps.annual.models import Article, Campaign, NewsFocus, Review, Revision
from apps.annual.news_map import news_map


@pytest.mark.django_db
def test_reviewed_map_is_public_and_matches_bundled_year(client, django_assert_num_queries):
    fallback = news_map(1)
    assert not NewsFocus.objects.exists()
    call_command("seed_annual")
    call_command("seed_annual")
    assert NewsFocus.objects.count() == 30
    with django_assert_num_queries(1):
        result = news_map(1)
    assert result["cities"] == fallback["cities"]
    assert result["placed"] == 29 and len(result["cities"]) == 10
    assert result["outside"] == fallback["outside"]
    assert [item["place"] for item in result["outside"]] == ["Londres, Reino Unido"]
    pending = result["rest"].paginator.count
    assert pending == fallback["rest"].paginator.count
    assert not NewsFocus.objects.filter(revision__place__name="México").exists()
    anchors = {}
    days = edition(anchors=anchors)["days"]
    assert pending + result["placed"] + len(result["outside"]) == sum(map(len, days.values()))
    for city in result["cities"]:
        for item in city["stories"]:
            key = item["day"].strftime("%m-%d")
            assert days[key][anchors[key].index(item["fragment"])]["title"] == item["title"]
    assert b"sin_punto=2#sin-punto" in client.get("/1967/atlas").content
    assert b'id="sin-punto" open' in client.get("/1967/atlas?sin_punto=1").content


@pytest.mark.django_db
def test_map_excludes_private_drafts_and_superseded_versions(client, django_user_model):
    call_command("seed_annual")
    ref = NewsFocus.objects.get(revision__article__seed="862/1967-07-17/0").revision
    owner = django_user_model.objects.create_user(username="fixture")
    campaign = Campaign.objects.create(owner=owner, epoch=1, name="Test")
    for scope in (campaign, None):
        article = Article.objects.create(edition=ref.article.edition, campaign=scope, version=1,
                                         published=int(bool(scope)))
        row = Revision.objects.create(article=article, number=1, place=ref.place, category=ref.category,
                                      title="hidden headline", body="body", provenance="fixture")
        Review.objects.create(revision=row, note="fixture")
        NewsFocus.objects.create(revision=row, canonical="hidden point", latitude=5, longitude=-90,
                                 precision="city", provenance="fixture")
    article = ref.article
    article.version = article.published = 2
    article.save()
    updated = Revision.objects.create(article=article, number=2, place=ref.place, category=ref.category,
                                      title="Replacement", body="body", provenance="fixture")
    Review.objects.create(revision=updated, note="fixture")
    call_command("seed_annual")
    assert not hasattr(updated, "focus")
    assert news_map(1)["placed"] == 28
    page = client.get("/1967/atlas?drift=1&campaign=1")
    assert page.status_code == 200 and b"hidden headline" not in page.content
    assert b"hidden point" not in page.content


@pytest.mark.django_db
def test_focus_precision_and_coordinate_validation():
    call_command("seed_annual")
    row = Revision.objects.filter(focus=None).first()
    for kind, lat, lon in [("region", 1, 1), ("country", 1, None), ("city", 91, 3),
                           ("city", 1, -181), ("city", None, None), ("unknown", None, None)]:
        focus = NewsFocus(revision=row, canonical="Test", latitude=lat, longitude=lon,
                          precision=kind, provenance="fixture")
        with pytest.raises(ValidationError):
            focus.full_clean()
        with pytest.raises(IntegrityError), transaction.atomic():
            focus.save()
    area = NewsFocus(revision=row, canonical="Test", precision="region", provenance="fixture")
    area.full_clean()
    area.save()
    assert news_map(1)["placed"] == 29
