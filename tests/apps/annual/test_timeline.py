from types import SimpleNamespace

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction

from apps.annual.editor import scope
from apps.annual.feed import edition
from apps.annual.models import Article, Campaign, Review, Revision, Timeline

pytestmark = pytest.mark.django_db


def test_shared_setting_separate_editions(admin_user, django_user_model):
    call_command("seed_annual")
    params = {"owner": admin_user, "epoch": 1}
    line = Timeline.objects.create(**params, drift_id=98472, setting="Synthetic setting")
    a, b = [Campaign.objects.create(**params, name=name, timeline=line) for name in ("A", "B")]
    assert a.identity != b.identity and a.identity.version == b.identity.version == 4
    assert a.timeline.setting == b.timeline.setting
    assert not scope(SimpleNamespace(owner=admin_user, epoch=2)).exists()
    other = django_user_model.objects.create_user(username="different")
    for owner, epoch in [(other, 1), (admin_user, 2)]:
        with pytest.raises(ValidationError):
            Campaign.objects.create(owner=owner, epoch=epoch, name="Out", timeline=line)
    basis = Revision.objects.get(article__seed="862/1967-01-01/0")
    article = Article.objects.create(campaign=a, edition=basis.article.edition, version=1, published=1)
    variant = Revision.objects.create(article=article, number=1, title="Private A", body="Example",
                                      category=basis.category, place=basis.place, provenance="Test")
    Review.objects.create(revision=variant, note="Test")
    assert edition(a)["days"]["01-01"][-1]["title"] == "Private A"
    assert edition(b) == edition()
    assert str(a.identity) not in str(edition(a))


def test_historical_zero_is_reserved(admin_user):
    for number in (1, 98472, 0, 98473, 1):
        row = Timeline(owner=admin_user, epoch=3, drift_id=number)
        if number in (1, 98472) and not Timeline.objects.filter(drift_id=number).exists():
            row.save()
        else:
            with pytest.raises(IntegrityError), transaction.atomic():
                row.save()
