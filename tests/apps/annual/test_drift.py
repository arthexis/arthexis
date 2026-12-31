"""Synthetic narrator records never participate in reader selection or publication."""
from datetime import date

import pytest
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction

from apps.annual import editor
from apps.annual.feed import edition
from apps.annual.models import (
    Article, Campaign, Drift, DriftCampaign, DriftDerivedEvent, DriftHistoricalReference,
    Edition, Revision,
)
from apps.annual.updates import updates
from apps.configuration.codec import ConfigurationError
from apps.governance.models import OwnerState
from apps.governance.services import bootstrap_owner

pytestmark = pytest.mark.django_db

DAY = "1967-01-01"
PRIVATE = "SYNTHETIC_NARRATOR_ONLY"


@pytest.fixture
def state(admin_user):
    bootstrap_owner(actor=admin_user)
    Edition.objects.create(day=DAY)
    return OwnerState.objects.get()


def fields(state):
    return dict(owner=state.owner, epoch=state.epoch, name=PRIVATE, operator_description="Example",
                root_event="Synthetic event", premise="Fixture", consequences="Sample")


def story(state, title, campaign=None, original=None, publish=True):
    copy = dict(title=title, body="Fixture", place="Example", category="Test",
                provenance="Sample", sources=["https://example.org/"])
    pk = editor.draft(state, None, 0, DAY, campaign, original, copy)["article"]
    if publish:
        editor.publish(state, pk, 1, "private" if campaign else "historical", "Reviewed")
    return Revision.objects.get(article_id=pk)


def test_coordinate_is_bounded_unique_and_stable(state):
    kwargs = fields(state)
    for number in (0, -1, 98473):
        with pytest.raises(ValidationError):
            Drift.objects.create(number=number, **kwargs)
    first = Drift.objects.create(number=1, **kwargs)
    Drift.objects.create(number=98472, **kwargs)
    for number in (0, 98473, 1):
        with pytest.raises(IntegrityError), transaction.atomic():
            Drift._base_manager.bulk_create([Drift(number=number, **kwargs)])
    first.number = 2
    with pytest.raises(ConfigurationError):
        first.save()
    with pytest.raises(ConfigurationError):
        Drift.objects.all().update(number=2)
    with pytest.raises(ConfigurationError):
        Drift.objects.bulk_create([Drift(number=2, **kwargs)])
    first.refresh_from_db()
    assert first.number == 1 and first.root_date is first.precision is None


def test_partial_dates_have_canonical_bounds(state):
    for number, precision, start in (
        (1, "year", date(1900, 1, 1)), (2, "month", date(1900, 2, 1)), (3, "day", date(1900, 2, 2))
    ):
        Drift.objects.create(number=number, precision=precision, root_date=start, **fields(state))
    for precision, start in (
        ("day", None), (None, date(1900, 1, 1)), ("year", date(1900, 2, 1)),
        ("month", date(1900, 1, 2)), ("other", date(1900, 1, 1)),
    ):
        bad = Drift(number=4, precision=precision, root_date=start, **fields(state))
        with pytest.raises(IntegrityError), transaction.atomic():
            Drift._base_manager.bulk_create([bad])


def test_reference_requires_the_exact_reviewed_history(state):
    drift = Drift.objects.create(number=1, **fields(state))
    first, other = story(state, "A"), story(state, "B")
    pending = story(state, "C", publish=False)
    private = story(state, "D", editor.campaign(state, "One")["campaign"])
    for article, pin in (
        (first.article, other), (private.article, None), (private.article, private),
        (pending.article, None), (pending.article, pending), (first.article, private),
    ):
        with pytest.raises(ValidationError):
            DriftHistoricalReference.objects.create(drift=drift, article=article, revision=pin, reason="Test")
    ref = DriftHistoricalReference.objects.create(
        drift=drift, article=first.article, revision=first, reason="Test"
    )
    DriftHistoricalReference.objects.create(drift=drift, article=other.article, reason="Test")
    with pytest.raises(ValidationError):
        DriftHistoricalReference.objects.create(drift=drift, article=first.article, reason="Duplicate")
    copy = dict(title="Revised", body="Sample", place="Example", category="Test",
                provenance="Sample", sources=["https://example.org/"])
    editor.draft(state, first.article_id, 1, DAY, None, None, copy)
    editor.publish(state, first.article_id, 2, "historical", "Reviewed")
    ref.refresh_from_db()
    ref.full_clean()
    assert ref.revision == first and ref.article.published == 2


def test_campaign_binding_and_causal_roles(state, django_user_model):
    drift = Drift.objects.create(number=1, **fields(state))
    other = Drift.objects.create(number=2, **fields(state))
    foreign = django_user_model.objects.create_user(username="other")
    for owner, epoch in ((foreign, state.epoch), (state.owner, state.epoch + 1)):
        campaign = Campaign.objects.create(owner=owner, epoch=epoch, name="Example")
        with pytest.raises(ValidationError):
            DriftCampaign.objects.create(drift=drift, campaign=campaign)
    first, second = [editor.campaign(state, name)["campaign"] for name in ("One", "Two")]
    DriftCampaign.objects.create(drift=drift, campaign_id=first)
    DriftCampaign.objects.create(drift=other, campaign_id=second)
    with pytest.raises(ValidationError):
        DriftCampaign.objects.create(drift=other, campaign_id=first)
    original = story(state, "Base")
    elsewhere = story(state, "Other", second)
    fiction = story(state, "New", first, publish=False)
    variant = story(state, "Changed", first, original.pk)
    next_day = Edition.objects.create(day="1967-01-02")
    wrong_day = Article.objects.create(edition=next_day, campaign_id=second, original=original)
    wrong_basis = Article.objects.create(edition_id=DAY, campaign_id=second, original=variant)
    for line, article in ((drift, original.article), (drift, elsewhere.article),
                          (other, wrong_day), (other, wrong_basis)):
        with pytest.raises(ValidationError):
            DriftDerivedEvent.objects.create(drift=line, article=article, role="trigger")
    with pytest.raises(IntegrityError), transaction.atomic():
        DriftDerivedEvent._base_manager.bulk_create([
            DriftDerivedEvent(drift=drift, article=fiction.article, role="other")
        ])
    DriftDerivedEvent.objects.create(drift=drift, article=fiction.article, role="precursor")
    DriftDerivedEvent.objects.create(drift=drift, article=variant.article, role="trigger")
    with pytest.raises(ValidationError):
        DriftDerivedEvent.objects.create(drift=drift, article=variant.article, role="consequence")
    fiction.article.refresh_from_db()
    assert fiction.article.published == 0


def test_no_narrator_surface_or_cross_campaign_content(state, client, settings, django_user_model):
    settings.PUBLIC_WEB = True
    call_command("seed_annual")
    before = edition(), updates()
    drift = Drift.objects.create(number=1, **fields(state))
    campaigns = [Campaign.objects.get(pk=editor.campaign(state, name)["campaign"])
                 for name in ("One", "Two")]
    for campaign, title in zip(campaigns, ("PRIVATE_A", "PRIVATE_B"), strict=True):
        DriftCampaign.objects.create(drift=drift, campaign=campaign)
        article = story(state, title, campaign.pk).article
        DriftDerivedEvent.objects.create(drift=drift, article=article, role="consequence")
    story(state, "UNREVIEWED", campaigns[0].pk, publish=False)
    assert before == (edition(), updates())
    for model in (Drift, DriftCampaign, DriftHistoricalReference, DriftDerivedEvent):
        assert not admin.site.is_registered(model) and not model._meta.default_permissions
    desk = f"/1967/mesa/{campaigns[0].pk}"
    for user in (None, django_user_model.objects.create_user(username="reader"),
                 django_user_model.objects.create_superuser(username="unrelated")):
        if user:
            client.force_login(user)
        assert client.get(desk).status_code == 404
        assert client.get("/workbench/annual/drift/").status_code in (302, 404)
        for path in ("/1967/01/01", "/1967/actualizaciones", "/1967/atlas"):
            response = client.get(path, {"drift": drift.number, "campaign": campaigns[0].pk})
            assert response.status_code == 200
            for marker in (PRIVATE, "PRIVATE_A", "PRIVATE_B", "UNREVIEWED"):
                assert marker.encode() not in response.content
    client.force_login(state.owner)
    response = client.get(desk)
    assert response.status_code == 200 and "no-store" in response["Cache-Control"]
    assert b"PRIVATE_A" in response.content and b"PRIVATE_B" not in response.content
    assert PRIVATE.encode() not in response.content and b"UNREVIEWED" not in response.content
