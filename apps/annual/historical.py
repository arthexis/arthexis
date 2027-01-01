"""Historical-only operations inside Drive's owner lock and operator context."""
from unicodedata import normalize
from urllib.parse import urlsplit
from uuid import UUID

from django.db.models import F, Q

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict

from . import editor
from .models import Article, EditorialReceipt, Revision


def _articles(day):
    return Article.objects.filter(edition_id=editor.parse(day), campaign=None, original=None)


def index(state, binding, day):
    """List historical heads for one edition, including unpublished revisions."""
    return {"articles": [editor.describe(row) for row in _articles(day).order_by("pk")]}


def read(state, binding, day, article, version):
    """Return one immutable revision with its sources and an exact review target."""
    editor.require(_articles(day).filter(pk=article).exists())
    record = editor.read(state, article, version)
    target = {"day": day, "article": article, "version": version, **record}
    return {**target, "review_digest": digest(target)}


def _key(text):
    return " ".join(normalize("NFC", text).casefold().split())


def _check_copy(day, article, copy):
    urls = copy["sources"]
    editor.require(urls and all("\x00" not in value for value in copy.values()
                                if isinstance(value, str)))
    editor.require(all(copy[key].strip() for key in ("title", "body", "place", "category", "provenance")))
    unique = set()
    for url in urls:
        try:
            parts = urlsplit(url)
            port = parts.port
        except ValueError as exc:
            raise ConfigurationError("Invalid citation.") from exc
        editor.require(parts.scheme == "https" and parts.hostname and parts.username is None
                       and not any(ord(c) <= 32 for c in url) and "\\" not in url)
        unique.add((parts.hostname, None if port == 443 else port,
                    parts.path or "/", parts.query, parts.fragment))
    editor.require(len(unique) == len(urls))
    # Compare current drafts AND the edition visible to readers. Corrections
    # retain their own identity. No fuzzy matching or network lookups.
    others = Revision.objects.filter(article__in=_articles(day).exclude(pk=article)).filter(
        Q(number=F("article__published")) | Q(number=F("article__version")))
    title, body = _key(copy["title"]), _key(copy["body"])
    for other_title, other_body in others.values_list("title", "body"):
        if title == _key(other_title) or body == _key(other_body):
            raise GovernanceConflict("Existing article in edition.")


def _receipt(row):
    revision = row.revision
    return {"command_id": str(row.command_id), "request_digest": row.request_digest,
            "receipt": row.pk, "operation": row.operation, "day": revision.article.edition_id.isoformat(),
            "article": revision.article_id, "version": revision.number, "revision": revision.pk,
            "published": row.published}


def _commit(state, binding, operation, command_id, arguments, apply):
    try:
        command = UUID(command_id)
    except ValueError as exc:
        raise ConfigurationError("Invalid command id.") from exc
    editor.require(str(command) == command_id and command.int)
    fingerprint = digest({"operation": operation, "arguments": arguments})
    previous = EditorialReceipt.objects.filter(command_id=command).first()
    if previous:
        if (previous.epoch, previous.binding_id, previous.request_digest) != (
                state.epoch, binding.pk, fingerprint):
            raise GovernanceConflict("Command already bound.")
        return _receipt(previous)
    result = apply(**arguments)
    revision = Revision.objects.get(article_id=result["article"], number=result["version"])
    return _receipt(EditorialReceipt.objects.create(
        binding=binding, epoch=state.epoch, command_id=command, request_digest=fingerprint,
        operation=operation, revision=revision, published=result["published"]))


def draft(state, binding, command_id, **arguments):
    """Append one sourced revision, leaving the public pointer untouched."""
    def apply(day, article, expected, copy):
        if article is not None:
            editor.require(_articles(day).filter(pk=article).exists())
        _check_copy(day, article, copy)
        return editor.draft(state, article, expected, day, None, None, copy)

    return _commit(state, binding, "draft", command_id, arguments, apply)


def publish(state, binding, command_id, **arguments):
    """Sign off exactly the reviewed historical article under optimistic locking."""
    def apply(day, article, expected, review_digest, review, destination):
        record = read(state, binding, day, article, expected)
        if record["review_digest"] != review_digest:
            raise GovernanceConflict("Review target changed.")
        editor.require("\x00" not in review and destination == "historical")
        editor.validate_citations(record["sources"])
        _check_copy(day, article, record)
        return editor.publish(state, article, expected, destination, review)

    return _commit(state, binding, "publish", command_id, arguments, apply)
