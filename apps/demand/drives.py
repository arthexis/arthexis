"""Local interactive drive ledger, with no provider or deployment authority."""
from uuid import UUID, uuid4

from django.utils import timezone
from django.urls import reverse

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, local_operation
from apps.workflows.models import ExecutionObservation, Transition, WorkflowInstance

from . import drive_contract as contract, release_train_drive, issue_drive_source
from .models import (
    Drive, DriveAbandonment, DriveAttempt, DriveCheckpoint, ProductRevision, StrategicRevision,
    StrategicAcceptance,
)


def _uuid(value):
    if type(value) is not UUID or not value.int:
        raise ConfigurationError("Nonzero command UUID required.")
    return value


def _id(value):
    if type(value) is not int or not 1 <= value <= contract.MAX_ID:
        raise ConfigurationError("Invalid drive resource identity.")
    return value


def _now():
    return int(timezone.now().timestamp())


def _context(story, product, workflow, epoch):
    """Resolve current canonical declarations, not artifact or gate verdicts."""
    if story.item.kind != "story" or story.lifecycle == "archived":
        raise GovernanceConflict("Drive requires an active story.")
    if story.item.revisions.order_by("-number").first().pk != story.pk:
        raise GovernanceConflict("Story revision changed; refresh.")
    if product.lifecycle == "retired" or product.product.revisions.order_by("-number").first().pk != product.pk:
        raise GovernanceConflict("Product revision changed or retired.")
    if not story.product_links.filter(product_revision=product).exists():
        raise ConfigurationError("Story must explicitly reference the product revision.")
    link_set = story.link_sets.order_by("-number").first()
    if link_set is None or not link_set.links.filter(kind="workflow", workflow=workflow).exists():
        raise ConfigurationError("Story must explicitly reference the workflow instance.")
    if workflow.status != "active":
        raise GovernanceConflict("Workflow is not active.")
    baseline = {"product": product.digest, "links": link_set.digest,
                "subject_version": workflow.subject.version}
    issue_binding = issue_drive_source.current_binding(story, epoch)
    if issue_binding:
        if issue_binding.workflow_id != workflow.pk or issue_binding.product_id != product.product_id:
            raise GovernanceConflict("Issue Drive mapping changed.")
        baseline["issue_source"] = issue_binding.source.digest
    binding = release_train_drive.resolve(story, link_set, epoch)
    if binding:
        baseline["release_train_binding"] = binding.digest
    # Bootstrap declaration digests, not artifacts, gate verdicts or authority.
    return {
        "story_revision_id": story.pk,
        "product_revision_id": product.pk,
        "workflow_instance_id": workflow.pk,
        "workflow_version": workflow.version,
        "workflow_step": workflow.step,
        "baseline_digest": digest(baseline),
        "gate_set_digest": digest({"criteria": story.criteria, "constraints": story.constraints}),
        "policy_digest": digest({"workflow": workflow.revision.digest, "contract": 1,
                                 "authority": "local_checkpoint_only"}),
        "owner_epoch": epoch,
    }, link_set



def _rows(story_revision_id, product_revision_id, workflow_instance_id):
    story = StrategicRevision.objects.filter(pk=story_revision_id).select_related("item").first()
    product = ProductRevision.objects.filter(pk=product_revision_id).select_related("product").first()
    workflow = WorkflowInstance.objects.filter(pk=workflow_instance_id).select_related("subject", "revision").first()
    if story is None or product is None or workflow is None:
        raise ConfigurationError("Unknown drive context.")
    return story, product, workflow


def _attempt_result(row):
    return {"drive_id": str(row.drive.key), "sequence": row.sequence,
            "handoff": row.document, "handoff_digest": row.digest,
            "prompt": contract.launch_prompt(row.document)}


def _receipt(row):
    drive_id = str(row.attempt.drive.key)
    inspect_path = reverse("admin:demand-drive-inspect", args=[drive_id])
    return {"drive_id": str(row.attempt.drive.key), "sequence": row.attempt.sequence,
            "checkpoint_id": row.pk, "report": row.report, "digest": row.digest,
            "state": row.state, "verification": "unverified", "acceptance": "not_evaluated",
            "inspect_path": inspect_path,
            "continue_prompt": (
                f"Continue Arthexis drive {drive_id}. Inspect its current canonical state, "
                "resolve blockers or stale context, and prepare the next bounded handoff only "
                "when eligible and explicitly authorized. Do not replay completed work."
            )}


def _same(row, fingerprint, auth):
    if (row.request_digest != fingerprint or row.actor_id != auth.actor_id
            or row.owner_epoch != auth.owner_epoch):
        raise GovernanceConflict("Drive command identity conflicts.")



def preview(*, actor, story_revision_id, product_revision_id, workflow_instance_id):
    """Return current context digest for an explicit owner-directed handoff."""
    ids = tuple(_id(x) for x in (story_revision_id, product_revision_id, workflow_instance_id))
    with local_operation(actor=actor, operation="drive.preview", resource=f"story:{ids[0]}") as auth:
        story, product, workflow = _rows(*ids)
        pins, _ = _context(story, product, workflow, auth.owner_epoch)
        drive = Drive.objects.filter(story=story.item, product=product.product, workflow=workflow).first()
        latest = drive.attempts.order_by("-sequence").first() if drive else None
        return {"pins": pins, "context_digest": digest(pins),
                "drive_id": str(drive.key) if drive else None,
                "sequence": latest.sequence if latest else 0,
                "pending_checkpoint": bool(latest and not _resolved(latest))}


def prepare(*, actor, story_revision_id, product_revision_id, workflow_instance_id,
            expected_context_digest, expected_sequence, command_id, ttl_seconds):
    """Persist a handoff; no chat is started and no execution is authorized."""
    ids = tuple(_id(x) for x in (story_revision_id, product_revision_id, workflow_instance_id))
    _uuid(command_id)
    contract._digest(expected_context_digest)
    contract._integer(expected_sequence, maximum=contract.MAX_REVISION - 1, minimum=0)
    contract._integer(ttl_seconds, maximum=86400, minimum=60)
    fingerprint = digest({"ids": list(ids), "context": expected_context_digest,
                          "sequence": expected_sequence, "ttl": ttl_seconds})
    with local_operation(actor=actor, operation="drive.prepare", resource=f"story:{ids[0]}") as auth:
        prior = DriveAttempt.objects.filter(command_id=command_id).first()
        if prior:
            _same(prior, fingerprint, auth)
            return _attempt_result(prior)
        story, product, workflow = _rows(*ids)
        pins, _ = _context(story, product, workflow, auth.owner_epoch)
        if digest(pins) != expected_context_digest:
            raise GovernanceConflict("Drive context changed; refresh.")
        drive = Drive.objects.filter(story=story.item, product=product.product, workflow=workflow).first()
        latest = drive.attempts.order_by("-sequence").first() if drive else None
        if expected_sequence != (latest.sequence if latest else 0):
            raise GovernanceConflict("Drive sequence changed; refresh.")
        if latest and not _resolved(latest):
            raise GovernanceConflict("Previous handoff is unresolved; inspect.")
        if drive is None:
            drive = Drive.objects.create(key=uuid4(), story=story.item,
                                         product=product.product, workflow=workflow)
        prepared = contract.handoff({"schema_version": 1, "drive_id": str(drive.key),
            "attempt_id": str(command_id), "expires_at": _now() + ttl_seconds, **pins})
        row = DriveAttempt.objects.create(drive=drive, sequence=expected_sequence + 1,
            command_id=command_id, request_digest=fingerprint, story_revision=story,
            product_revision=product, document=prepared["document"], digest=prepared["digest"],
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)
        return _attempt_result(row)



def _scope_evidence(refs, link_set, workflow):
    """Require existing scoped references; do not evaluate their quality."""
    for ref in refs:
        kind, pk = ref["kind"], ref["id"]
        if kind == "transition":
            valid = Transition.objects.filter(pk=pk, instance=workflow).exists()
        elif kind == "execution_observation":
            valid = ExecutionObservation.objects.filter(pk=pk, execution__occurrence__instance=workflow).exists()
        elif kind == "strategic_acceptance":
            valid = StrategicAcceptance.objects.filter(pk=pk, link_set=link_set).exists()
        else:
            valid = link_set.links.filter(kind=kind, target_id=pk).exists()
        if not valid:
            raise ConfigurationError("Evidence reference is outside the pinned story or workflow.")


def record_checkpoint(*, actor, attempt_id, report):
    """Append a single reported checkpoint, with exact replay and stale fencing."""
    _uuid(attempt_id)
    if type(report) is not dict:
        raise ConfigurationError("Invalid checkpoint.")
    command_id = UUID(contract._uuid(report.get("command_id")))
    fingerprint = digest({"attempt_id": str(attempt_id), "report": report})
    with local_operation(actor=actor, operation="drive.checkpoint", resource=f"attempt:{attempt_id}") as auth:
        prior = DriveCheckpoint.objects.filter(command_id=command_id).first()
        if prior:
            _same(prior, fingerprint, auth)
            return _receipt(prior)
        row = DriveAttempt.objects.filter(command_id=attempt_id).first()
        if row is None:
            raise ConfigurationError("Unknown drive attempt.")
        if row.owner_epoch != auth.owner_epoch or row.actor_id != auth.actor_id:
            raise GovernanceConflict("Drive attempt belongs to a superseded owner epoch.")
        if DriveAbandonment.objects.filter(attempt=row).exists():
            raise GovernanceConflict("Drive attempt abandoned.")
        if DriveCheckpoint.objects.filter(attempt=row).exists():
            raise GovernanceConflict("Drive attempt already checkpointed.")
        story, product, workflow = _rows(row.story_revision_id, row.product_revision_id, row.drive.workflow_id)
        pins, links = _context(story, product, workflow, auth.owner_epoch)
        result = contract.checkpoint(row.document, report, current_pins=pins,
                                     now=_now(), criterion_count=len(story.criteria))
        _scope_evidence(result["report"]["evidence_refs"], links, workflow)
        saved = DriveCheckpoint.objects.create(attempt=row, command_id=command_id,
            request_digest=fingerprint, report=result["report"], digest=result["digest"],
            state=result["state"], actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)
        return _receipt(saved)


# These are advisory actions, not workflow transitions or provider permissions.
# Prefer reconciliation and review over advancement whenever evidence is uncertain.
_CONTINUATION_STEPS = (
    "reconcile_existing_effect", "review_new_manifest", "review_native_failure",
    "refresh_or_review_evidence", "reconcile_native_deployment",
    "verify_runtime_activation", "verify_native_merge_admission", "verify_dependencies",
)


def _continuation(latest, receipt, abandonment, *, current, expired, binding):
    """Project one bounded next action without creating effects or granting authority."""
    plan = {"schema_version": 1, "handoff_digest": latest.digest,
            "policy_digest": latest.document["policy_digest"], "action": "inspect_existing_work",
            "binding_digest": None, "manifest_digest": None, "inspection_digest": None,
            "component": None, "expected_head": None, "expected_base": None,
            "observed_merge": None, "evidence_digest": None, "execution_authorized": False}
    if not current:
        plan["action"] = "review_changed_context"
    elif expired:
        plan["action"] = "review_expired_handoff"
    elif abandonment:
        plan["action"] = "review_abandoned_handoff"
    elif receipt:
        # Reports resolve an attempt, but never prove acceptance or authorize a
        # transition. A fresh owner-directed handoff is required for later work.
        if receipt.report["next_action"] == "stop":
            plan["action"] = "stop"
        elif receipt.state == "blocked":
            plan["action"] = "resolve_blockers"
        elif receipt.state == "awaiting_continuation" and receipt.report["next_action"] == "continue":
            plan["action"] = "prepare_next_handoff"
        else:
            plan["action"] = "review_checkpoint"
        plan["evidence_digest"] = receipt.digest
    elif binding:
        # Reuse fresh local ReleaseTrain projections, including effect
        # reconciliation. Never turn a proposed action into native authority.
        plan.update(binding_digest=binding.digest, manifest_digest=binding.train.digest)
        try:
            advisory = release_train_drive.advisory(binding)
            plan["inspection_digest"] = advisory["inspection_digest"]
            components = advisory["components"]
            selected = next((row for step in _CONTINUATION_STEPS
                             for row in components if row["next_step"] == step), None)
            if selected:
                plan.update(action=selected["next_step"], component=selected["key"],
                            expected_head=selected["head"], expected_base=selected["base"],
                            observed_merge=selected["merge_commit"], evidence_digest=digest(selected))
            elif components and all(row["next_step"] == "activation_observed" for row in components):
                plan["action"] = "review_acceptance"
                plan["evidence_digest"] = digest([digest(row) for row in components])
            else:
                plan["action"] = "refresh_or_review_evidence"
        except (ConfigurationError, GovernanceConflict):
            plan["action"] = "refresh_or_review_evidence"
    return {**plan, "digest": digest(plan)}


def inspect(*, actor, drive_id):
    """Read latest handoff and checkpoint; never claim live chat progress."""
    _uuid(drive_id)
    with local_operation(actor=actor, operation="drive.inspect", resource=f"drive:{drive_id}") as auth:
        drive = Drive.objects.filter(key=drive_id).first()
        if drive is None:
            raise ConfigurationError("Unknown drive.")
        latest = drive.attempts.order_by("-sequence").first()
        receipt = DriveCheckpoint.objects.filter(attempt=latest).first()
        abandonment = DriveAbandonment.objects.filter(attempt=latest).first()
        current = False
        binding = None
        try:
            story, product, workflow = _rows(latest.story_revision_id, latest.product_revision_id, drive.workflow_id)
            pins, links = _context(story, product, workflow, auth.owner_epoch)
            current = all(latest.document[k] == v for k, v in pins.items())
            if current:
                binding = release_train_drive.resolve(story, links, auth.owner_epoch)
        except (ConfigurationError, GovernanceConflict):
            current = False
        expired = _now() >= latest.document["expires_at"]
        return {"drive_id": str(drive.key), "sequence": latest.sequence,
                "context_current": current, "handoff_expired": expired,
                "handoff": latest.document, "handoff_digest": latest.digest,
                "checkpoint": _receipt(receipt) if receipt else None,
                "abandonment": _abandonment(abandonment),
                "chat_status": "unknown",
                "continuation": _continuation(latest, receipt, abandonment, current=current,
                                              expired=expired, binding=binding)}


def _resolved(attempt):
    return (DriveCheckpoint.objects.filter(attempt=attempt).exists()
            or DriveAbandonment.objects.filter(attempt=attempt).exists())


def _abandonment(row):
    if row is None:
        return None
    return {"abandonment_id": row.pk, "attempt_id": str(row.attempt.command_id),
            "reason": row.reason, "state": "abandoned", "chat_status": "unknown"}


def abandon(*, actor, attempt_id, reason, command_id):
    """Close a local handoff by explicit owner decision, even if stale or expired.

    This neither cancels a provider job nor releases an execution reservation.
    """
    _uuid(attempt_id)
    _uuid(command_id)
    contract._text(reason, 240)
    fingerprint = digest({"attempt_id": str(attempt_id), "reason": reason})
    with local_operation(actor=actor, operation="drive.abandon", resource=f"attempt:{attempt_id}") as auth:
        prior = DriveAbandonment.objects.filter(command_id=command_id).first()
        if prior:
            _same(prior, fingerprint, auth)
            return _abandonment(prior)
        row = DriveAttempt.objects.filter(command_id=attempt_id).first()
        if row is None:
            raise ConfigurationError("Unknown drive attempt.")
        if _resolved(row):
            raise GovernanceConflict("Drive attempt already resolved.")
        receipt = DriveAbandonment.objects.create(attempt=row, command_id=command_id,
            reason=reason, request_digest=fingerprint, actor_id=auth.actor_id,
            owner_epoch=auth.owner_epoch)
        return _abandonment(receipt)


def history(*, actor, drive_id, after_sequence=0, limit=20):
    """Enumerate immutable handoff outcomes without importing chat transcripts."""
    _uuid(drive_id)
    contract._integer(after_sequence, maximum=contract.MAX_REVISION, minimum=0)
    contract._integer(limit, maximum=50)
    with local_operation(actor=actor, operation="drive.history", resource=f"drive:{drive_id}"):
        drive = Drive.objects.filter(key=drive_id).first()
        if drive is None:
            raise ConfigurationError("Unknown drive.")
        rows = list(drive.attempts.filter(sequence__gt=after_sequence)
                    .order_by("sequence")[:limit + 1])
        results = []
        for row in rows[:limit]:
            receipt = DriveCheckpoint.objects.filter(attempt=row).first()
            abandonment = DriveAbandonment.objects.filter(attempt=row).first()
            results.append({"sequence": row.sequence, "handoff": row.document,
                            "handoff_digest": row.digest,
                            "checkpoint": _receipt(receipt) if receipt else None,
                            "abandonment": _abandonment(abandonment)})
        return {"drive_id": str(drive.key), "attempts": results,
                "next_cursor": rows[limit - 1].sequence if len(rows) > limit else None}


def context(*, actor, drive_id, attempt_id, handoff_digest):
    """Resolve a locator into current story context, not an execution grant."""
    _uuid(drive_id)
    _uuid(attempt_id)
    contract._digest(handoff_digest)
    with local_operation(actor=actor, operation="drive.context", resource=f"drive:{drive_id}") as auth:
        row = DriveAttempt.objects.filter(drive__key=drive_id, command_id=attempt_id).first()
        if row is None or row.digest != handoff_digest:
            raise ConfigurationError("Unknown or mismatched handoff.")
        if row.actor_id != auth.actor_id or row.owner_epoch != auth.owner_epoch:
            raise GovernanceConflict("Drive attempt belongs to a superseded owner epoch.")
        if _resolved(row) or _now() >= row.document["expires_at"]:
            raise GovernanceConflict("Handoff resolved or expired; inspect.")
        story, product, workflow = _rows(row.story_revision_id, row.product_revision_id, row.drive.workflow_id)
        pins, _ = _context(story, product, workflow, auth.owner_epoch)
        if any(row.document[key] != value for key, value in pins.items()):
            raise GovernanceConflict("Drive context changed; refresh.")
        previous = DriveCheckpoint.objects.filter(attempt__drive=row.drive,
            attempt__sequence__lt=row.sequence).order_by("-attempt__sequence").first()
        binding = issue_drive_source.current_binding(story, auth.owner_epoch)
        provenance = ({"locator": f"https://github.com/{binding.source.repository.name}/issues/{binding.source.number}",
                       "source_digest": binding.source.digest, "source_revision": binding.source.document["updated_at"],
                       "execution_mode": "automatic"} if binding else None)
        return {"handoff": row.document, "handoff_digest": row.digest,
                **({"issue_source": provenance} if provenance else {}),
                "product": {"key": product.product.key, "name": product.name},
                "story": {"key": story.item.key, "title": story.title,
                          "outcome": story.outcome, "criteria": story.criteria,
                          "constraints": story.constraints},
                "workflow": {"step": workflow.step, "version": workflow.version},
                "previous_checkpoint": _receipt(previous) if previous else None,
                "execution_authorized": False, "quality_gates_evaluated": False}


def release_train_context(*, actor, drive_id, attempt_id, handoff_digest):
    """Resolve the bound train through a current v1 handoff, never a supplied train key."""
    with local_operation(actor=actor, operation="drive.release_train.context",
                         resource=f"drive:{drive_id}") as auth:
        context(actor=actor, drive_id=drive_id, attempt_id=attempt_id, handoff_digest=handoff_digest)
        row = DriveAttempt.objects.get(drive__key=drive_id, command_id=attempt_id)
        story, product, workflow = _rows(row.story_revision_id, row.product_revision_id, row.drive.workflow_id)
        _, links = _context(story, product, workflow, auth.owner_epoch)
        binding = release_train_drive.resolve(story, links, auth.owner_epoch)
        if binding is None:
            raise ConfigurationError("No release train bound to this handoff.")
        return {"handoff_digest": handoff_digest, **release_train_drive.advisory(binding)}


def _release_binding(row, epoch):
    story, product, workflow = _rows(row.story_revision_id, row.product_revision_id, row.drive.workflow_id)
    pins, links = _context(story, product, workflow, epoch)
    if any(row.document.get(key) != value for key, value in pins.items()):
        raise GovernanceConflict("Drive context changed; refresh.")
    binding = release_train_drive.resolve(story, links, epoch)
    if binding is None:
        raise ConfigurationError("No release train bound to this handoff.")
    return binding


def release_train_checkpoint(*, actor, attempt_id, report, inspection_id, inspection_digest):
    """Atomically save a v1 checkpoint plus a scoped historical inspection reference."""
    from .models import ReleaseTrainCheckpointEvidence, ReleaseTrainInspection

    _uuid(attempt_id)
    _id(inspection_id)
    contract._digest(inspection_digest)
    with local_operation(actor=actor, operation="drive.release_train.checkpoint",
                         resource=f"attempt:{attempt_id}") as auth:
        row = DriveAttempt.objects.filter(command_id=attempt_id).first()
        if row is None or (row.actor_id, row.owner_epoch) != (auth.actor_id, auth.owner_epoch):
            raise GovernanceConflict("Drive attempt unavailable for current owner.")
        if type(report) is not dict or row.digest != digest(row.document) or report.get("handoff_digest") != row.digest:
            raise ConfigurationError("Handoff integrity mismatch.")
        prior = ReleaseTrainCheckpointEvidence.objects.filter(checkpoint__attempt=row).first()
        if prior:
            expected = digest({"checkpoint": prior.checkpoint.digest, "binding": prior.binding.digest,
                               "inspection_id": inspection_id, "inspection_digest": inspection_digest})
            if (prior.digest != expected or prior.inspection_id != inspection_id
                    or prior.inspection.digest != inspection_digest
                    or (prior.actor_id, prior.owner_epoch) != (auth.actor_id, auth.owner_epoch)):
                raise GovernanceConflict("Checkpoint evidence replay conflicts.")
            receipt = record_checkpoint(actor=actor, attempt_id=attempt_id, report=report)
            return {"checkpoint": receipt, "evidence_id": prior.pk, "evidence_digest": prior.digest,
                    "inspection_id": inspection_id, "inspection_digest": inspection_digest}
        if _resolved(row):
            raise GovernanceConflict("Existing handoff outcome cannot be amended.")
        binding = _release_binding(row, auth.owner_epoch)
        inspection = ReleaseTrainInspection.objects.filter(pk=inspection_id, train=binding.train,
            owner_epoch=auth.owner_epoch, actor_id=auth.actor_id).first()
        if (inspection is None or inspection.digest != inspection_digest
                or digest(inspection.document) != inspection.digest
                or inspection.document.get("manifest_digest") != binding.train.digest):
            raise ConfigurationError("Inspection outside pinned release train.")
        receipt = record_checkpoint(actor=actor, attempt_id=attempt_id, report=report)
        fingerprint = digest({"checkpoint": receipt["digest"], "binding": binding.digest,
                              "inspection_id": inspection_id, "inspection_digest": inspection_digest})
        evidence = ReleaseTrainCheckpointEvidence.objects.create(checkpoint_id=receipt["checkpoint_id"],
            binding=binding, inspection=inspection, digest=fingerprint,
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)
        return {"checkpoint": receipt, "evidence_id": evidence.pk, "evidence_digest": fingerprint,
                "inspection_id": inspection_id, "inspection_digest": inspection_digest}


def _active_release_binding(actor, drive_id, attempt_id, handoff_digest, epoch):
    context(actor=actor, drive_id=drive_id, attempt_id=attempt_id, handoff_digest=handoff_digest)
    row = DriveAttempt.objects.get(drive__key=drive_id, command_id=attempt_id)
    return _release_binding(row, epoch)


def release_train_track_effect(*, actor, drive_id, attempt_id, handoff_digest, component,
                               phase, target, request_id, revision, command_id):
    with local_operation(actor=actor, operation="drive.release_train.track",
                         resource=f"drive:{drive_id}") as auth:
        binding = _active_release_binding(actor, drive_id, attempt_id, handoff_digest, auth.owner_epoch)
        return release_train_drive.track(binding, actor_id=auth.actor_id, epoch=auth.owner_epoch,
            component=component, phase=phase, target=target, request_id=request_id,
            revision=revision, command_id=command_id)


def release_train_reconcile(*, actor, drive_id, attempt_id, handoff_digest):
    from .models import ReleaseTrainEffect

    _uuid(drive_id)
    _uuid(attempt_id)
    contract._digest(handoff_digest)
    with local_operation(actor=actor, operation="drive.release_train.reconcile",
                         resource=f"drive:{drive_id}") as auth:
        if DriveCheckpoint.objects.filter(attempt__drive__key=drive_id,
                                          attempt__command_id=attempt_id).exists():
            # A resolved checkpoint can observe later receipts, even after the
            # source issue closes. It cannot renew the original handoff.
            evidence = _historical_checkpoint_evidence(auth, drive_id, attempt_id, handoff_digest)
            binding = evidence.binding
        else:
            binding = _active_release_binding(actor, drive_id, attempt_id, handoff_digest, auth.owner_epoch)
        rows = ReleaseTrainEffect.objects.filter(binding=binding, owner_epoch=auth.owner_epoch).order_by("pk")
        return {"binding_digest": binding.digest, "effects": [release_train_drive.effect_state(row) for row in rows],
                "execution_authorized": False}


def release_train_refresh(*, actor, drive_id, attempt_id, handoff_digest):
    """Queue the existing collector for exact known pull IDs, including closed PRs."""
    from . import github_work, release_trains
    from .models import PullRequest

    with local_operation(actor=actor, operation="drive.release_train.refresh",
                         resource=f"drive:{drive_id}") as auth:
        binding = _active_release_binding(actor, drive_id, attempt_id, handoff_digest, auth.owner_epoch)
        selections = {}
        for item in binding.train.manifest["components"]:
            repo = release_trains._repository(item)
            selected = selections.setdefault(repo.pk, set())
            if PullRequest.objects.filter(repository=repo, external_id=item["pull_id"], number=item["number"]).exists():
                selected.add(item["pull_id"])
        tickets = [{"repository_id": pk, "refresh_id": github_work.request_refresh(actor=actor,
                    repository_id=pk, key="train:"+binding.digest, pulls=sorted(ids))}
                   for pk, ids in sorted(selections.items())]
        return {"binding_digest": binding.digest, "tickets": tickets, "execution_authorized": False}


def _historical_checkpoint_evidence(auth, drive_id, attempt_id, handoff_digest):
    """Resolve an exact immutable reference without consulting mutable story/source pins."""
    from .models import ReleaseTrainCheckpointEvidence

    evidence = ReleaseTrainCheckpointEvidence.objects.select_related(
        "checkpoint__attempt", "binding__train", "binding__story_revision",
        "binding__link_set", "inspection").filter(
        checkpoint__attempt__drive__key=drive_id, checkpoint__attempt__command_id=attempt_id,
        checkpoint__attempt__digest=handoff_digest, actor_id=auth.actor_id,
        owner_epoch=auth.owner_epoch).first()
    if evidence is None:
        raise ConfigurationError("Checkpoint evidence unavailable.")
    checkpoint = evidence.checkpoint
    attempt = checkpoint.attempt
    binding = evidence.binding
    inspection = evidence.inspection
    expected = digest({"checkpoint": checkpoint.digest, "binding": binding.digest,
                       "inspection_id": inspection.pk, "inspection_digest": inspection.digest})
    if (expected != evidence.digest or digest(attempt.document) != attempt.digest
            or digest(checkpoint.report) != checkpoint.digest
            or checkpoint.report.get("handoff_digest") != attempt.digest
            or digest(inspection.document) != inspection.digest
            or inspection.document.get("manifest_digest") != binding.train.digest
            or inspection.train_id != binding.train_id
            or binding.story_revision_id != attempt.story_revision_id
            or any((row.actor_id, row.owner_epoch) != (auth.actor_id, auth.owner_epoch)
                   for row in (attempt, checkpoint, binding, inspection))):
        raise ConfigurationError("Checkpoint evidence integrity mismatch.")
    resolved = release_train_drive.resolve(binding.story_revision, binding.link_set, auth.owner_epoch)
    if resolved is None or resolved.pk != binding.pk:
        raise ConfigurationError("Checkpoint binding integrity mismatch.")
    return evidence


def release_train_checkpoint_reference(*, actor, drive_id, attempt_id, handoff_digest):
    """Read historical scoped evidence without altering a resolved checkpoint."""
    _uuid(drive_id)
    _uuid(attempt_id)
    contract._digest(handoff_digest)
    with local_operation(actor=actor, operation="drive.release_train.checkpoint_reference",
                         resource=f"drive:{drive_id}") as auth:
        evidence = _historical_checkpoint_evidence(auth, drive_id, attempt_id, handoff_digest)
        return {"evidence_id": evidence.pk, "evidence_digest": evidence.digest,
                "inspection_id": evidence.inspection_id, "inspection_digest": evidence.inspection.digest}


def release_train_prepare_merge(*, actor, drive_id, attempt_id, handoff_digest, component, command_id):
    """Correlate before any separately authorized native GitHub merge."""
    with local_operation(actor=actor, operation="drive.release_train.prepare_merge",
                         resource=f"drive:{drive_id}") as auth:
        binding = _active_release_binding(actor, drive_id, attempt_id, handoff_digest, auth.owner_epoch)
        return release_train_drive.prepare_merge(binding, actor_id=auth.actor_id,
            epoch=auth.owner_epoch, component=component, command_id=command_id)
