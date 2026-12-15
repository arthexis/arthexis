"""Owner-scoped curation and decision context; advisory, never execution authority."""
from django.db.models import OuterRef, Subquery
from apps.configuration.codec import ConfigurationError
from apps.governance.services import GovernanceConflict, local_operation
from . import mausoleum_contract as contract
from .models import MausoleumEpitaph, MausoleumProposal, MausoleumDisposition, StrategicRevision


def _entries(epoch):
    rows = MausoleumEpitaph.objects.filter(owner_epoch=epoch)
    latest = rows.filter(key=OuterRef("key")).order_by("-number").values("pk")[:1]
    return list(rows.filter(pk=Subquery(latest)).order_by("key")[:101])


def _publish(auth, document, expected):
    document = contract.normalize_entry(document)
    if type(expected) is not int or expected < 0:
        raise ConfigurationError("Invalid epitaph version.")
    current = MausoleumEpitaph.objects.filter(owner_epoch=auth.owner_epoch, key=document["key"]).order_by("-number").first()
    if (current.number if current else 0) != expected:
        raise GovernanceConflict("Epitaph changed; refresh.")
    if current and current.document == document:
        return current
    if current is None and len(_entries(auth.owner_epoch)) >= 100:
        raise GovernanceConflict("Archive capacity reached.")
    return MausoleumEpitaph.objects.create(key=document["key"], number=expected+1, document=document,
                                         owner_epoch=auth.owner_epoch, actor_id=auth.actor_id)


def publish(*, actor, document, expected):
    with local_operation(actor=actor, operation="mausoleum.curate", resource="mausoleum") as auth:
        return _publish(auth, document, expected)


def archive(*, actor):
    with local_operation(actor=actor, operation="mausoleum.read", resource="mausoleum") as auth:
        return _entries(auth.owner_epoch)


def install_seeds(*, actor):
    from .mausoleum_seeds import SEEDS
    with local_operation(actor=actor, operation="mausoleum.curate", resource="mausoleum") as auth:
        existing = {row.key for row in _entries(auth.owner_epoch)}
        for entry in SEEDS:
            if entry["key"] not in existing:
                _publish(auth, entry, 0)


def _story(story_id):
    story = StrategicRevision.objects.filter(pk=story_id, item__kind="story").select_related("item").first()
    if story is None or story.lifecycle == "archived" or story.item.revisions.order_by("-number").first().pk != story.pk:
        raise GovernanceConflict("Current active story required.")
    return story


def proposal(story, epoch):
    """Internal projection: caller must have admitted the current owner epoch."""
    return MausoleumProposal.objects.filter(story=story, owner_epoch=epoch).order_by("-number").first()


def revise_proposal(*, actor, story_id, expected, labels, context):
    if type(labels) is not list or len(labels) > 32 or type(expected) is not int or expected < 0:
        raise ConfigurationError("Invalid decision context.")
    labels = sorted({contract._label(label) for label in labels})
    context = contract.bounded_text(context, 1000, optional=True)
    with local_operation(actor=actor, operation="mausoleum.refine", resource=f"story:{story_id}") as auth:
        story = _story(story_id)
        current = proposal(story, auth.owner_epoch)
        if (current.number if current else 0) != expected:
            raise GovernanceConflict("Proposal changed; refresh.")
        if current and current.labels == labels and current.context == context:
            return current
        return MausoleumProposal.objects.create(story=story, number=expected+1, labels=labels, context=context,
                                               owner_epoch=auth.owner_epoch, actor_id=auth.actor_id)


def projection(story, epoch):
    """Pure read projection inside an already authorized Drive or Refine operation."""
    current = proposal(story, epoch)
    if current is None or not current.labels:
        return []
    matches = contract.applicable_warnings(
        entries=[row.document for row in _entries(epoch)], decision_labels=current.labels,
        proposal_context={"story": story.item_id, "context": current.context},
    )
    dispositions = {row.token: row for row in MausoleumDisposition.objects.filter(
        owner_epoch=epoch, story=story.item, token__in=[m["dismissal_token"] for m in matches])}
    for match in matches:
        disposition = dispositions.get(match["dismissal_token"])
        match["disposition"] = disposition.disposition if disposition else "advisory"
        match["reason"] = disposition.reason if disposition else ""
    return matches


def refine(*, actor, story_id):
    with local_operation(actor=actor, operation="mausoleum.refine.read", resource=f"story:{story_id}") as auth:
        story = _story(story_id)
        current = proposal(story, auth.owner_epoch)
        return {"number": current.number if current else 0, "labels": current.labels if current else [],
                "context": current.context if current else "", "warnings": projection(story, auth.owner_epoch)}


def dispose(*, actor, story_id, token, disposition, reason):
    if disposition not in ("dismissed", "revisit"):
        raise ConfigurationError("Unknown advisory disposition.")
    reason = contract.bounded_text(reason, 500, optional=disposition == "dismissed")
    with local_operation(actor=actor, operation="mausoleum.disposition", resource=f"story:{story_id}") as auth:
        story = _story(story_id)
        matches = projection(story, auth.owner_epoch)
        match = next((m for m in matches if m["dismissal_token"] == token), None)
        if match is None:
            raise GovernanceConflict("Warning changed; refresh.")
        prior = MausoleumDisposition.objects.filter(owner_epoch=auth.owner_epoch, story=story.item, token=token).first()
        if prior:
            if prior.disposition != disposition or prior.reason != reason:
                raise GovernanceConflict("Disposition already recorded.")
            return prior
        return MausoleumDisposition.objects.create(story=story.item, token=token,
            disposition=disposition, reason=reason, owner_epoch=auth.owner_epoch, actor_id=auth.actor_id)
