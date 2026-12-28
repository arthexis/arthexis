from datetime import date

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command

from apps.annual.feed import edition
from apps.annual.models import Article, Campaign, ColumnPlacement, Review, Revision

pytestmark = pytest.mark.django_db


def approve():
    call_command("seed_annual")
    before = edition()
    call_command("seed_notices")
    call_command("seed_notices")
    assert before == edition()
    assert ColumnPlacement.objects.filter(column="notice").count() == 26
    assert ColumnPlacement.objects.filter(column="local").count() == 7
    for placement in ColumnPlacement.objects.all():
        placement.full_clean()
        rev = placement.article.revision_set.get()
        assert rev.citation_set.exists() and len(rev.body) < 200
        Review.objects.create(revision=rev, note="Test only")
    Article.objects.filter(seed__startswith="notice67/").update(published=1)


def test_briefs_are_scoped_and_alternatives_inherit_placement(admin_user):
    approve()
    public = edition()
    assert sum(x.get("column") == "local" for x in public["days"]["12-27"]) == 3
    base = Revision.objects.get(article__seed="notice67/dog")
    camps = [
        Campaign.objects.create(owner=admin_user, epoch=1, name=n) for n in ["a", "b"]
    ]
    for original in [None, base]:
        article = Article.objects.create(
            edition=base.article.edition,
            campaign=camps[0],
            original=original,
            version=1,
            published=1,
        )
        if original is None:
            bad = ColumnPlacement(
                article=article, column="notice", through=date(1967, 1, 21)
            )
            with pytest.raises(ValidationError):
                bad.full_clean()
            ColumnPlacement.objects.create(
                article=article, column="notice", through=date(1967, 1, 24)
            )
        draft = Revision.objects.create(
            article=article,
            number=1,
            title="Prueba ficticia",
            body="[[blanco|azul]]" if original else "Ejemplo inventado",
            place=base.place,
            category=base.category,
            provenance="Test",
        )
        Review.objects.create(revision=draft, note="Test")
    assert edition() == edition(camps[1]) == public
    rows = edition(camps[0])["days"]["01-22"]
    alt = next(x for x in rows if x.get("kind") == "alternative")
    assert alt["column"] == "notice" and alt["body"][0]["text"] == "azul"
    assert rows[-1]["period"] == ["1967-01-22", "1967-01-24"]
    assert not any(x["body"] == base.body for x in rows)
