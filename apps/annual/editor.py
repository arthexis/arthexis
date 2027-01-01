"""Owner-only append and sign-off operations, called within the provider lock."""
from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import URLValidator
from django.db.models import Q

from apps.configuration.codec import ConfigurationError
from apps.governance.services import GovernanceConflict

from .models import (
    Article,
    Campaign,
    Category,
    Citation,
    Edition,
    Place,
    Review,
    POLARITY_CODES,
    Revision,
    Source,
)
from .ribbons import segments


def require(condition):
    if not condition:
        raise ConfigurationError("Invalid annual record.")


def scope(state):
    return Campaign.objects.filter(owner=state.owner, epoch=state.epoch)


def visible(state):
    return Article.objects.filter(Q(campaign=None) | Q(campaign__in=scope(state)))


def campaign(state, name):
    require(name.strip())
    row, _ = scope(state).get_or_create(name=name, defaults={
        "owner": state.owner, "epoch": state.epoch})
    return {"campaign": row.pk}


def locate(state, article, expected):
    row = visible(state).select_for_update().filter(pk=article).first()
    if not row:
        raise PermissionDenied
    if row.version != expected:
        raise GovernanceConflict("Stale revision.")
    return row


def parse(day):
    try:
        value = date.fromisoformat(day)
    except ValueError as exc:
        raise ConfigurationError("Invalid date.") from exc
    require(value.year == 1967 and value.isoformat() == day)
    require(Edition.objects.filter(pk=value).exists())
    return value


def describe(row):
    return {"kind": row.kind, "article": row.pk, "version": row.version, "published": row.published,
            "campaign": row.campaign_id, "original_revision": row.original_id}


def index(state, day):
    return {"articles": [describe(a) for a in visible(state).filter(
        edition_id=parse(day)).order_by("pk")]}


def read(state, article, version):
    row = Revision.objects.filter(article__in=visible(state), article_id=article,
                                  number=version).first()
    require(row)
    return {"kind": row.article.kind, "revision": row.pk, "title": row.title, "body": row.body,
            "place": row.place.name, "category": row.category.name,
            "provenance": row.provenance, "review": row.review.note if hasattr(row, "review") else "",
            "polarity": row.polarity,
            "sources": list(row.citation_set.order_by("pk").values_list("source__url", flat=True))}


def validate_citations(urls):
    """Validate references locally without fetching them."""
    for url in urls:
        try:
            URLValidator(schemes=["https"])(url)
        except ValidationError as exc:
            raise ConfigurationError("Invalid citation.") from exc


def draft(state, article, expected, day, campaign, original_revision, copy):
    day = parse(day)
    urls = copy["sources"]
    require(all(v.strip() for k, v in copy.items() if k not in ("sources", "polarity")))
    polarity = copy.get("polarity", "")
    require(polarity in POLARITY_CODES)
    require((campaign or urls) and len(set(urls)) == len(urls))
    validate_citations(urls)
    if original_revision:
        segments(copy["title"], headline=True)
        segments(copy["body"])
    if article:
        row = locate(state, article, expected)
        if "polarity" not in copy:
            polarity = Revision.objects.get(article=row, number=expected).polarity
        require((row.edition_id, row.campaign_id, row.original_id) ==
                (day, campaign, original_revision))
    else:
        require(expected == 0)
        if campaign:
            require(scope(state).filter(pk=campaign).exists())
        if original_revision:
            require(campaign and Revision.objects.filter(
                pk=original_revision, article__campaign=None, article__edition_id=day,
                review__isnull=False).exists())
            if Article.objects.filter(campaign_id=campaign, original__article_id=Revision.objects.get(pk=original_revision).article_id).exists():
                raise GovernanceConflict("Existing variant.")
        row = Article.objects.create(edition_id=day, campaign_id=campaign,
                                     original_id=original_revision)
    if not Article.objects.filter(pk=row.pk, version=expected).update(version=expected + 1):
        raise GovernanceConflict("Stale draft.")
    row.version += 1
    revision = Revision.objects.create(
        article=row, number=row.version, author=state.owner, title=copy["title"],
        body=copy["body"], polarity=polarity, provenance=copy["provenance"],
        place=Place.objects.get_or_create(name=copy["place"])[0],
        category=Category.objects.get_or_create(name=copy["category"])[0])
    for url in urls:
        Citation.objects.create(revision=revision, source=Source.objects.get_or_create(url=url)[0])
    return describe(row)


def publish(state, article, expected, destination, review):
    row = locate(state, article, expected)
    require(review.strip() and destination == ("private" if row.campaign_id else "historical"))
    revision = row.revision_set.get(number=expected)
    require(row.campaign_id or revision.citation_set.exists())
    if not Article.objects.filter(pk=row.pk, version=expected,
                                  published__lt=expected).update(published=expected):
        raise GovernanceConflict("Already published.")
    Review.objects.create(revision=revision, reviewer=state.owner, note=review)
    row.published = expected
    return describe(row)
