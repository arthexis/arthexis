"""Owner-bound release train continuation over the existing Drive lifecycle."""
from uuid import UUID

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, local_operation
from . import release_trains
from .models import ReleaseTrainDriveBinding, StrategicRevision
from .products import _int


def _document(story_id, links_id, train):
    return {"story_revision_id": story_id, "link_set_id": links_id,
            "train_id": train.pk, "manifest_digest": train.digest}


def resolve(story, links, epoch):
    """Resolve only the exact current story/link-set attachment."""
    row = ReleaseTrainDriveBinding.objects.select_related("train").filter(link_set=links).first()
    if row is None:
        return None
    train = release_trains._train(row.train.key)
    if (row.story_revision_id != story.pk or row.owner_epoch != epoch or train.owner_epoch != epoch
            or row.digest != digest(_document(story.pk, links.pk, train))):
        raise GovernanceConflict("Release train binding changed or belongs to a previous owner.")
    return row


def bind(*, actor, story_revision_id, link_set_id, train_key, expected_manifest_digest, command_id):
    """Attach an immutable manifest to an existing reviewed story link set."""
    _int(story_revision_id)
    _int(link_set_id)
    if type(command_id) is not UUID or not command_id.int:
        raise ConfigurationError("Exact nonzero command UUID required.")
    with local_operation(actor=actor, operation="drive.release_train.bind",
                         resource=f"story:{story_revision_id}") as auth:
        train = release_trains._train(train_key)
        if train.owner_epoch != auth.owner_epoch or train.digest != expected_manifest_digest:
            raise GovernanceConflict("Release train manifest or owner epoch changed.")
        document = _document(story_revision_id, link_set_id, train)
        fingerprint = digest(document)
        prior = ReleaseTrainDriveBinding.objects.filter(command_id=command_id).first()
        if prior:
            if (prior.digest, prior.actor_id, prior.owner_epoch) != (fingerprint, auth.actor_id, auth.owner_epoch):
                raise GovernanceConflict("Binding command conflicts.")
            return {**document, "binding_id": prior.pk, "binding_digest": fingerprint}
        story = StrategicRevision.objects.filter(pk=story_revision_id, item__kind="story").first()
        if (story is None or story.lifecycle == "archived"
                or story.item.revisions.order_by("-number").first().pk != story.pk):
            raise GovernanceConflict("Current active story required.")
        links = story.link_sets.order_by("-number").first()
        if (links is None or links.pk != link_set_id or links.owner_epoch != auth.owner_epoch
                or not links.links.filter(kind="workflow").exists()):
            raise GovernanceConflict("Current story link set with workflow required.")
        if ReleaseTrainDriveBinding.objects.filter(link_set=links).exists():
            raise GovernanceConflict("Story link set already has a frozen train.")
        row = ReleaseTrainDriveBinding.objects.create(story_revision=story, link_set=links, train=train,
            command_id=command_id, digest=fingerprint, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)
        return {**document, "binding_id": row.pk, "binding_digest": fingerprint}


def advisory(binding):
    """Re-evaluate the last imported checks against current local projections."""
    train = binding.train
    last = train.inspections.filter(owner_epoch=binding.owner_epoch).order_by("-pk").first()
    rows = train.manifest["components"]
    checks = []
    if last:
        if digest(last.document) != last.digest or last.document["manifest_digest"] != train.digest:
            raise ConfigurationError("Release train inspection integrity mismatch.")
        checks = [item["check_evidence"] for item in last.document["components"] if item["check_evidence"]]
    evidence = release_trains._ci_evidence(checks, {r["key"]: r for r in rows})
    states = {}
    for row in rows:
        state = release_trains._assessment(row, evidence.get(row["key"]))
        for dep in row["depends_on"]:
            if dep["requires"] == "activation":
                state["blockers"].append("activation_unverified:" + dep["key"])
            elif states[dep["key"]]["source"] != "merged":
                state["blockers"].append("merge_unverified:" + dep["key"])
        states[row["key"]] = {
            **{k: row[k] for k in ("repository", "number", "head", "base", "depends_on")},
            **{k: state[k] for k in ("key", "source", "ci", "blockers")},
        }
    next_action = "verify_native_admission_and_transition"
    if any(s["source"] == "revision_changed" for s in states.values()):
        next_action = "review_new_manifest"
    elif any(s["source"] not in ("open", "merged") or s["ci"] != "reported_green" for s in states.values()):
        next_action = "refresh_or_review_evidence"
    return {"train_key": train.key, "manifest_digest": train.digest,
            "binding_digest": binding.digest, "inspection_id": last.pk if last else None,
            "inspection_digest": last.digest if last else None,
            "components": list(states.values()), "next_action": next_action,
            "execution_authorized": False}
