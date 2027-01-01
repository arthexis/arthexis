"""Bounded editorial changes shared by Workbench and the historical provider."""
import re
from datetime import date
from urllib.parse import urlsplit
from uuid import UUID

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator

from apps.base.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, local_operation

from .feed import public_revisions
from .models import Bitacora, BitacoraArticle, BitacoraEditReceipt, BitacoraEntry, Source

COMMON = {"title", "summary", "published"}
ENTRY = {"start", "end", "precision", "place", "source", "evidence", "context", "revisions"}
LIMITS = {"title": 180, "summary": 6000, "start": 10, "end": 10, "precision": 5,
          "place": 160, "source": 1000, "evidence": 400}


def _require(condition):
    if not condition:
        raise ConfigurationError("Invalid Bitácora record.")


def _target(bitacora, entry):
    _require(type(bitacora) is str and 0 < len(bitacora) <= 80
             and re.fullmatch(r"[a-z0-9_-]+", bitacora))
    _require(type(entry) is str and len(entry) <= 100
             and (not entry or re.fullmatch(r"[a-z0-9_-]+", entry)))


def _receipt_query(bitacora, entry):
    return BitacoraEditReceipt.objects.filter(bitacora_slug=bitacora, entry_slug=entry)


def _snapshot(bitacora, entry):
    _target(bitacora, entry)
    log = Bitacora.objects.filter(slug=bitacora).first()
    if not log:
        return None, ""
    if entry:
        row = log.entries.filter(slug=entry).select_related("source").first()
        if not row:
            return None, ""
        data = dict(title=row.title, summary=row.summary, published=row.published,
                    start=row.start.isoformat(), end=row.end.isoformat(), precision=row.precision,
                    place=row.place, source=row.source.url, evidence=row.evidence, context=row.context,
                    revisions=list(row.article_links.order_by("revision_id").values_list("revision_id", flat=True)))
    else:
        data = dict(title=log.name, summary=log.summary, published=log.published)
    tail = _receipt_query(bitacora, entry).order_by("-pk").values_list("command_id", flat=True).first()
    # Include the immutable receipt head so an edit followed by a revert cannot
    # make an old form or tool call appear current again.
    return data, digest({"bitacora": bitacora, "entry": entry, "copy": data, "head": str(tail) if tail else None})


def read(*, actor, bitacora, entry):
    """Read one editable record and its exact optimistic concurrency token."""
    with local_operation(actor=actor, operation="annual.bitacora.read", resource="annual"):
        content, token = _snapshot(bitacora, entry)
        return {"bitacora": bitacora, "entry": entry, "copy": content, "expected": token}


def _validate_copy(content, entry):
    _require(type(content) is dict and content.keys() == (COMMON | ENTRY if entry else COMMON))
    for key, maximum in LIMITS.items():
        if key in content:
            value = content[key]
            _require(type(value) is str and len(value) <= maximum and "\x00" not in value)
    _require(content["title"].strip() and content["summary"].strip() and type(content["published"]) is bool)
    if entry:
        _require(type(content["context"]) is bool and content["evidence"].strip())
        revisions = content["revisions"]
        _require(type(revisions) is list and len(revisions) <= 16
                 and all(type(n) is int and 0 < n <= 2**53 - 1 for n in revisions)
                 and len(set(revisions)) == len(revisions))
        try:
            for key in ("start", "end"):
                _require(date.fromisoformat(content[key]).isoformat() == content[key])
            url = content["source"]
            parsed = urlsplit(url)
            _ = parsed.port
            URLValidator(schemes=["https"])(url)
            _require(parsed.hostname and parsed.username is None and parsed.password is None
                     and not any(ord(c) <= 32 for c in url) and "\\" not in url)
        except (ValidationError, ValueError) as exc:
            raise ConfigurationError("Invalid date or source.") from exc


def _apply(bitacora, entry, content):
    log = Bitacora.objects.filter(slug=bitacora).first()
    if not entry:
        log = log or Bitacora(slug=bitacora)
        log.name, log.summary, log.published = content["title"], content["summary"], content["published"]
        log.full_clean()
        log.save()
        return
    _require(log is not None)
    # Only current public historical revisions can be attached. Old links can
    # be explicitly removed or re-reviewed against the new published revision.
    revisions = content["revisions"]
    _require(public_revisions().filter(pk__in=revisions).count() == len(revisions))
    row = log.entries.filter(slug=entry).first() or BitacoraEntry(bitacora=log, slug=entry)
    for key in ("title", "summary", "published", "precision", "place", "evidence", "context"):
        setattr(row, key, content[key])
    row.start, row.end = date.fromisoformat(content["start"]), date.fromisoformat(content["end"])
    row.source = Source.objects.get_or_create(url=content["source"])[0]
    row.save()
    row.article_links.exclude(revision_id__in=revisions).delete()
    for revision_id in revisions:
        BitacoraArticle.objects.get_or_create(entry=row, revision_id=revision_id)


def _result(receipt):
    return {"command_id": str(receipt.command_id), "receipt": receipt.pk,
            "bitacora": receipt.bitacora_slug, "entry": receipt.entry_slug,
            "expected": receipt.result_digest, "published": receipt.after["published"]}


def edit(*, actor, binding, command_id, bitacora, entry, expected, copy, review):
    """Create or edit exactly one target; explicit visibility and review required."""
    _target(bitacora, entry)
    _validate_copy(copy, entry)
    _require(type(expected) is str and (not expected or re.fullmatch(r"[0-9a-f]{64}", expected)))
    _require(type(review) is str and 0 < len(review.strip()) <= 400 and len(review) <= 400
             and "\x00" not in review)
    try:
        command = UUID(command_id)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ConfigurationError("Invalid command id.") from exc
    _require(str(command) == command_id and command.int)
    normalized = {**copy}
    if entry:
        normalized["revisions"] = sorted(copy["revisions"])
    fingerprint = digest(dict(bitacora=bitacora, entry=entry, expected=expected, copy=normalized, review=review))
    with local_operation(actor=actor, operation="annual.bitacora.edit", resource="annual") as authority:
        binding_id = binding.pk if binding else None
        previous = BitacoraEditReceipt.objects.filter(command_id=command).first()
        if previous:
            if (previous.actor_id, previous.epoch, previous.binding_id, previous.request_digest) != (
                    authority.actor_id, authority.owner_epoch, binding_id, fingerprint):
                raise GovernanceConflict("Command already bound.")
            return _result(previous)
        before, actual = _snapshot(bitacora, entry)
        if expected != actual:
            raise GovernanceConflict("Bitácora changed; refresh.")
        try:
            _apply(bitacora, entry, normalized)
        except ValidationError as exc:
            raise ConfigurationError("Invalid Bitácora dates or content.") from exc
        after, _ = _snapshot(bitacora, entry)
        # Use a separate random receipt identity (command UUID) for concurrency
        # and idempotency; the stored digest is computed before receipt insert.
        receipt = BitacoraEditReceipt.objects.create(
            command_id=command, request_digest=fingerprint, bitacora_slug=bitacora,
            entry_slug=entry, actor_id=authority.actor_id, epoch=authority.owner_epoch,
            binding_id=binding_id, review=review, before=before, after=after,
            result_digest=digest({"bitacora": bitacora, "entry": entry, "copy": after, "head": command_id}))
        return _result(receipt)


def bitacora_read(state, binding, bitacora, entry):
    """Historical federation read; caller identity is resolved by the publications relay."""
    return read(actor=state.owner, bitacora=bitacora, entry=entry)


def bitacora_edit(state, binding, **arguments):
    """Historical federation write; no authority is accepted in arguments."""
    return edit(actor=state.owner, binding=binding, **arguments)
