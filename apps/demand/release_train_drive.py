"""Owner-bound release train continuation over the existing Drive lifecycle."""
from uuid import UUID

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, local_operation
from . import release_trains, repository_runtime, strategic_links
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


def _current_story_links(story_revision_id, owner_epoch):
    story = StrategicRevision.objects.filter(pk=story_revision_id, item__kind="story").first()
    if (story is None or story.lifecycle == "archived"
            or story.item.revisions.order_by("-number").first().pk != story.pk):
        raise GovernanceConflict("Current active story required.")
    links = story.link_sets.order_by("-number").first()
    if (links is None or links.owner_epoch != owner_epoch
            or not links.links.filter(kind="workflow").exists()):
        raise GovernanceConflict("Current story link set with workflow required.")
    return story, links


def binding_preview(*, actor, story_revision_id):
    """Discover only the current reviewed link set and any immutable attachment."""
    _int(story_revision_id)
    with local_operation(actor=actor, operation="drive.release_train.binding_preview",
                         resource=f"story:{story_revision_id}") as auth:
        story, links = _current_story_links(story_revision_id, auth.owner_epoch)
        reviewed = strategic_links.inspect(actor=actor, key=story.item.key,
                                            revision=story.number)["link_set"]
        if reviewed["link_set_id"] != links.pk:
            raise GovernanceConflict("Current story link set changed.")
        binding = resolve(story, links, auth.owner_epoch)
        return {"story_revision_id": story.pk, "link_set_id": links.pk,
                "link_set_digest": reviewed["digest"], "owner_epoch": auth.owner_epoch,
                "workflow_instance_ids": [link["target_id"] for link in reviewed["links"]
                                          if link["kind"] == "workflow"],
                "binding_id": binding.pk if binding else None,
                "train_key": binding.train.key if binding else None,
                "manifest_digest": binding.train.digest if binding else None,
                "binding_digest": binding.digest if binding else None, "execution_authorized": False}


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
        story, links = _current_story_links(story_revision_id, auth.owner_epoch)
        if links.pk != link_set_id:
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
    from .models import ReleaseTrainEffect
    effects = [effect_state(effect) for effect in ReleaseTrainEffect.objects.filter(binding=binding)]
    states = {}
    for row in rows:
        state = release_trains._assessment(row, evidence.get(row["key"]))
        for dep in row["depends_on"]:
            if dep["requires"] == "activation":
                if not states[dep["key"]]["activation_verified"]:
                    state["blockers"].append("activation_unverified:" + dep["key"])
            elif not states[dep["key"]]["merge_commit"]:
                state["blockers"].append("merge_unverified:" + dep["key"])
        merged = (state["projection"] or {}).get("merge_commit") if state["source"] == "merged" else None
        proofs = repository_runtime.component_activation(row, merged, binding.owner_epoch)
        targets = row.get("activation_targets", [])
        active = bool(targets) and len(proofs) == len(targets)
        component_effects = [effect for effect in effects if effect["component"] == row["key"]]
        if any(e["status"] == "reconcile_required" for e in component_effects):
            step = "reconcile_existing_effect"
        elif state["source"] == "revision_changed":
            step = "review_new_manifest"
        elif any(b.startswith(("merge_unverified:", "activation_unverified:")) for b in state["blockers"]):
            step = "verify_dependencies"
        elif active:
            step = "activation_observed"
        elif any(e["status"] == "terminal_failure" for e in component_effects) and not any(
                e["status"] == "terminal_success" for e in component_effects):
            step = "review_native_failure"
        elif merged:
            step = ("verify_runtime_activation" if any(e["status"] == "terminal_success" for e in component_effects)
                    else "reconcile_native_deployment")
        elif state["source"] == "open" and state["ci"] == "reported_green":
            step = "verify_native_merge_admission"
        else:
            step = "refresh_or_review_evidence"
        states[row["key"]] = {
            "merge_commit": merged, "next_step": step,
            "activation_targets": targets, "activation_verified": active, "activation_evidence": proofs,
            **{k: row[k] for k in ("repository", "number", "head", "base", "depends_on")},
            **{k: state[k] for k in ("key", "source", "ci", "blockers")},
        }
    next_action = "verify_native_admission_and_transition"
    if any(e["status"] == "reconcile_required" for e in effects):
        next_action = "reconcile_existing_effects"
    elif any(s["source"] == "revision_changed" for s in states.values()):
        next_action = "review_new_manifest"
    elif all(s["source"] == "merged" and s["activation_verified"] and
             s["next_step"] == "activation_observed" for s in states.values()):
        next_action = "activation_observed"
    elif any(s["source"] not in ("open", "merged") or (s["source"] == "open" and
             s["ci"] != "reported_green") for s in states.values()):
        next_action = "refresh_or_review_evidence"
    return {"train_key": train.key, "manifest_digest": train.digest,
            "binding_digest": binding.digest, "inspection_id": last.pk if last else None,
            "inspection_digest": last.digest if last else None,
            "components": list(states.values()), "next_action": next_action,
            "execution_authorized": False}


def _component(binding, key):
    from .products import _key
    _key(key)
    for item in binding.train.manifest["components"]:
        if item["key"] == key:
            return item
    raise ConfigurationError("Unknown release train component.")


def _merge(item):
    """Native fresh PR projection, not a fixture or a model-reported merge."""
    from . import github_work
    from .models import PullRequest
    repo = release_trains._repository(item)
    try:
        cache = github_work.require_current(repo)
    except ConfigurationError:
        return "unknown", None
    pull = PullRequest.objects.filter(repository=repo, external_id=item["pull_id"],
        number=item["number"], conflict=False, live_observed_at=cache.captured_at).first()
    row = next((x for x in cache.pulls if x["id"] == item["pull_id"]), None)
    if pull is None or row is None or pull.live_projection != row:
        return "unknown", None
    if row["head"] != item["head"]:
        return "revision_changed", None
    if row["state"] == "merged" and row.get("merge_commit"):
        return "merge_observed", row["merge_commit"]
    if row["state"] == "open" and row["base"] != item["base"]:
        return "revision_changed", None
    return "unknown", None


def _effect_document(binding, component, phase, target, request_id, revision):
    return {"binding_digest": binding.digest, "component": component, "phase": phase,
            "target": target, "request_id": request_id, "revision": revision}


def effect_state(effect):
    """Only exact provider evidence resolves an uncertain external effect."""
    from .models import RepositoryDeployment
    item = _component(effect.binding, effect.component)
    expected = _effect_document(effect.binding, effect.component, effect.phase,
                                effect.target, effect.request_id, effect.revision)
    if effect.digest != digest(expected):
        raise ConfigurationError("Release effect identity mismatch.")
    status, merged = _merge(item)
    receipt = None
    if effect.phase == "merge":
        status = status if status != "unknown" else "reconcile_required"
    else:
        repo = release_trains._repository(item)
        receipt = RepositoryDeployment.objects.filter(repository=repo, target=effect.target,
            request_id=effect.request_id, owner_epoch=effect.owner_epoch).first()
        status = "reconcile_required"
        if receipt:
            if (digest(receipt.document) != receipt.digest
                    or receipt.document["revision"] != effect.revision
                    or receipt.document["target"] != effect.target
                    or receipt.document["request_id"] != effect.request_id
                    or receipt.document["external_id"] != item["repository_id"]
                    or receipt.document["state"] != ("succeeded" if receipt.succeeded else "failed")):
                raise ConfigurationError("Deployment receipt identity mismatch.")
            status = "terminal_success" if receipt.succeeded else "terminal_failure"
    return {**expected, "effect_id": effect.pk, "effect_digest": effect.digest,
            "status": status, "observed_merge_commit": merged,
            "receipt_id": receipt.pk if receipt else None, "receipt_digest": receipt.digest if receipt else None,
            "retry_authorized": False, "execution_authorized": False,
            "activation_verified": bool(effect.phase == "deployment" and merged == effect.revision
                and repository_runtime.current(repository=repo, target=effect.target,
                    revision=effect.revision, epoch=effect.owner_epoch))}


def track(binding, *, actor_id, epoch, component, phase, target, request_id, revision, command_id):
    """Correlate an existing native action; never dispatch, reserve or retry it."""
    import re
    from .change_fixtures import _sha
    from .models import ReleaseTrainEffect

    item = _component(binding, component)
    _sha(revision)
    if type(command_id) is not UUID or not command_id.int or epoch != binding.owner_epoch:
        raise ConfigurationError("Invalid effect command.")
    if phase == "merge":
        if target != "" or request_id != "" or revision != item["head"]:
            raise ConfigurationError("Merge must reference the exact frozen PR head.")
    elif phase == "deployment":
        if (type(target) is not str or not re.fullmatch(r"[a-z][a-z0-9-]{1,63}", target)
                or type(request_id) is not str or not re.fullmatch(r"[0-9a-f]{32}", request_id)):
            raise ConfigurationError("Exact native deployment request required.")
    else:
        raise ConfigurationError("Unknown release effect phase.")
    document = _effect_document(binding, component, phase, target, request_id, revision)
    fingerprint = digest(document)
    prior = ReleaseTrainEffect.objects.filter(command_id=command_id).first()
    if prior:
        if (prior.digest, prior.actor_id, prior.owner_epoch) != (fingerprint, actor_id, epoch):
            raise GovernanceConflict("Effect command conflicts.")
        return effect_state(prior)
    slot = ReleaseTrainEffect.objects.filter(binding=binding, component=component, phase=phase, target=target)
    prior = slot.filter(request_id=request_id).first()
    if prior:
        if prior.digest == fingerprint and prior.owner_epoch == epoch and prior.actor_id == actor_id:
            return effect_state(prior)
        raise GovernanceConflict("Existing correlation conflicts.")
    if phase == "deployment" and _merge(item) != ("merge_observed", revision):
        raise GovernanceConflict("Exact native merged revision required for deployment correlation.")
    if any(effect_state(old)["status"] != "terminal_failure" for old in slot):
        raise GovernanceConflict("Existing correlation must be reconciled; no automatic retry.")
    if request_id and ReleaseTrainEffect.objects.filter(target=target, request_id=request_id).exists():
        raise GovernanceConflict("Native request is already correlated.")
    if ReleaseTrainEffect.objects.filter(binding=binding).count() >= 32:
        raise ConfigurationError("Release effect budget exceeded.")
    row = ReleaseTrainEffect.objects.create(binding=binding, component=component, phase=phase,
        target=target, request_id=request_id, revision=revision, command_id=command_id,
        digest=fingerprint, actor_id=actor_id, owner_epoch=epoch)
    return effect_state(row)


def prepare_merge(binding, *, actor_id, epoch, component, command_id):
    """Return one native exact-head merge intent, with durable prior correlation.

    No merge is issued here. The caller must independently verify GitHub's live
    required checks, base, mergeability and review rules and use its existing
    authorized native merge operation. A replay returns reconciliation only.
    """
    from .models import ReleaseTrainEffect

    item = _component(binding, component)
    if type(command_id) is not UUID or not command_id.int or epoch != binding.owner_epoch:
        raise ConfigurationError("Invalid merge intent.")
    expected = _effect_document(binding, component, "merge", "", "", item["head"])
    fingerprint = digest(expected)
    prior = ReleaseTrainEffect.objects.filter(command_id=command_id).first()
    if prior:
        if (prior.digest, prior.actor_id, prior.owner_epoch) != (fingerprint, actor_id, epoch):
            raise GovernanceConflict("Merge intent conflicts.")
        return {"effect": effect_state(prior), "native_request": None,
                "next_action": "reconcile_existing_effect", "execution_authorized": False}
    if ReleaseTrainEffect.objects.filter(binding=binding, component=component, phase="merge").exists():
        raise GovernanceConflict("Existing merge correlation; reconcile instead.")
    result = advisory(binding)
    state = next(s for s in result["components"] if s["key"] == component)
    if result["next_action"] == "reconcile_existing_effects" or state["next_step"] != "verify_native_merge_admission":
        raise GovernanceConflict("Merge not ready for native admission.")
    effect = track(binding, actor_id=actor_id, epoch=epoch, component=component, phase="merge",
                   target="", request_id="", revision=item["head"], command_id=command_id)
    return {"effect": effect, "native_request": {
        "repository_full_name": item["repository"], "pr_number": item["number"],
        "expected_head_sha": item["head"], "expected_base_sha": item["base"]},
        "next_action": "verify_native_admission", "execution_authorized": False}
