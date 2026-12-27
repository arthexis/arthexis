import csv
from io import StringIO

import pytest
from django.core.exceptions import PermissionDenied
from django.core.management import call_command

from apps.annual import coverage as report
from apps.annual.models import Article, Campaign, Citation, Revision, Source
from apps.governance.models import OwnerState
from apps.governance.services import bootstrap_owner

pytestmark = pytest.mark.django_db


def test_report(monkeypatch):
    assert report.summary(report.coverage()) == {
        "min": 0,
        "max": 0,
        "median": 0,
        "below": 365,
    }
    call_command("seed_annual")
    rows = report.coverage()
    assert report.summary(rows) == {"min": 1, "max": 3, "median": 1, "below": 269}
    assert len({r["date"] for r in rows}) == 365
    assert sum(r["unique_news"] for r in rows) == 463
    assert not report.summary(report.coverage(threshold=1))["below"]
    revision = Revision.objects.first()
    Citation.objects.create(
        revision=revision, source=Source.objects.create(url="https://example.org/test")
    )
    assert sum(r["articles"] for r in report.coverage()) == 463
    Article.objects.filter(pk=revision.article_id).update(published=0)
    assert sum(r["drafts"] for r in report.coverage()) == 1
    calendar = {
        k: {"events": [{"id": "e"}, {"id": "e"}]} for k in ("01-01", "01-02", "01-03")
    }
    monkeypatch.setattr(report, "_references", lambda: (calendar, [], {}, {}, {}))
    assert sorted(r["date"] for r in report.coverage() if r["active_events"] == 1) == [
        "1967-01-01",
        "1967-01-02",
        "1967-01-03",
    ]
    stream = StringIO()
    call_command("annual_coverage", stdout=stream, stderr=StringIO())
    assert len(list(csv.DictReader(StringIO(stream.getvalue())))) == 365


def test_scoped_private_counts(admin_user, django_user_model):
    bootstrap_owner(actor=admin_user)
    state = OwnerState.objects.get()
    mine = Campaign.objects.create(owner=admin_user, epoch=state.epoch, name="Private")
    other = django_user_model.objects.create_superuser(username="other")
    for user in (None, other):
        with pytest.raises(PermissionDenied):
            report.coverage(actor=user, campaign_id=mine.pk)
    assert "fiction" not in report.coverage()[0]
    assert (
        "campaign_drafts" in report.coverage(actor=admin_user, campaign_id=mine.pk)[0]
    )


def test_variants_never_contribute_to_public_history(admin_user):
    from apps.annual.models import Review

    bootstrap_owner(actor=admin_user)
    state = OwnerState.objects.get()
    call_command("seed_annual")
    source = Revision.objects.first()
    public = report.coverage()
    cases = []
    for index in range(2):
        group = Campaign.objects.create(
            owner=admin_user, epoch=state.epoch, name=str(index)
        )
        cases.append(group)
        for n in range(2 + index):
            a = Article.objects.create(
                edition=source.article.edition,
                campaign=group,
                original=source if n == 0 else None,
                version=1,
                published=1,
            )
            r = Revision.objects.create(
                article=a,
                number=1,
                title="Fixture",
                body="Test",
                category=source.category,
                place=source.place,
                provenance="Synthetic",
            )
            Review.objects.create(revision=r, note="Test only")
    assert report.coverage() == public
    for i, campaign in enumerate(cases):
        scoped = report.coverage(actor=admin_user, campaign_id=campaign.pk)
        assert sum(row["fiction"] for row in scoped) == 1 + i
        assert sum(row["altered"] for row in scoped) == 1
        assert sum(row["unique_news"] for row in scoped) == 463
