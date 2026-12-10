"""Owner-governed plan preparation and approval. No apply or provider admission."""

from uuid import UUID

from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.demand.change_fixtures import _sha
from apps.demand.contracts import positive
from apps.demand.changes import _evidence, _package
from apps.demand.models import PackagePull
from apps.demand.services import FRESHNESS_WINDOW
from apps.events.services import publish
from apps.governance.services import local_operation

from .fixtures import FixtureDocument, TARGETS, catalog, validate, variables
from .models import DeploymentPlan, FixtureObservation, PlanApproval


class PlanConflict(ConfigurationError):
    """Missing evidence, conflicting identity or invalidated approval."""


def ingest(*, actor, source):
    if type(source) is not FixtureDocument:
        raise ConfigurationError("Only source-owned fixtures are supported.")
    payload, entry, target, stamp = source.read()
    fingerprint = digest(payload)
    with local_operation(actor=actor, operation="deployment.observe", resource=entry["id"]):
        if stamp > timezone.now():
            raise ConfigurationError("Future observation rejected.")
        prior = FixtureObservation.objects.filter(delivery_id=source.delivery_id).first()
        if prior is not None:
            if (prior.kind, prior.catalog, prior.target, prior.digest, prior.catalog_digest) != (source.kind, entry["id"], target, fingerprint, entry["digest"]):
                raise PlanConflict("Delivery identity reused.")
            return prior
        row = FixtureObservation.objects.create(
            delivery_id=source.delivery_id, kind=source.kind, catalog=entry["id"], target=target,
            payload=payload, digest=fingerprint, observed_at=stamp, catalog_digest=entry["digest"],
        )
        publish(event_type="deployment.fixture.observed", producer="deployments",
                payload={"observation_id": row.pk})
        return row


def _latest(kind, key, target, now):
    rows = FixtureObservation.objects.filter(kind=kind, catalog=key, target=target)
    row = rows.order_by("-observed_at", "pk").first()
    if row is None:
        return None, "unknown"
    entry, actual_target, stamp = validate(kind, row.payload)
    if (entry["id"] != key or actual_target != target or stamp != row.observed_at
            or digest(row.payload) != row.digest):
        raise PlanConflict("Observation integrity mismatch.")
    if row.catalog_digest != entry["digest"]:
        return row, "catalog-changed"
    if rows.filter(observed_at=row.observed_at).exclude(digest=row.digest, catalog_digest=row.catalog_digest).exists():
        return row, "conflict"
    if row.observed_at > now or row.observed_at < now - FRESHNESS_WINDOW:
        return row, "stale"
    return row, "current"


def _reference(row, status):
    return {"id": row.pk if row else None, "digest": row.digest if row else None,
            "status": status}


def _state(row, status, desired):
    """Requested, staged, activated and runtime are independent claims."""
    fields = ("source_revision", "staged_revision", "activated_revision",
              "installation_state", "runtime_state")
    historical = {key: row.payload[key] for key in fields} if row else None
    current = historical if status == "current" else {
        "source_revision": None, "staged_revision": None, "activated_revision": None,
        "installation_state": "unknown", "runtime_state": "unknown",
    }
    return {"desired_revision": desired, "observation": _reference(row, status),
            "current": current, "historical": historical,
            "desired_activated": current["installation_state"] == "activated"
            and current["activated_revision"] == desired,
            "runtime_healthy": current["runtime_state"] == "healthy"}


def _proposal(*, auth, package_id, pull_id, catalog_id, targets, phase, operation, revision, extra_vars, canary_acceptance=None):
    positive(package_id)
    positive(pull_id)
    _sha(revision)
    entry = catalog(catalog_id)
    values = variables(extra_vars)
    if (type(targets) is not list or not 1 <= len(targets) <= len(TARGETS)
            or any(type(item) is not str or item not in TARGETS for item in targets)
            or len(set(targets)) != len(targets)):
        raise ConfigurationError("Exact distinct fixture target list required.")
    if phase not in ("canary", "rollout") or operation not in ("install", "update"):
        raise ConfigurationError("Invalid planning phase or operation.")
    if phase == "canary" and targets != ["fixture-canary"]:
        raise PlanConflict("Canary scope must be the exact designated target.")
    package = _package(package_id)
    evidence, reasons, merged = _evidence(package)
    fingerprint = digest(evidence)
    accepted = package.decisions.order_by("-sequence").first()
    blockers = ["package:" + reason for reason in reasons]
    if (not merged or accepted is None or accepted.kind != "accepted"
            or accepted.sequence != package.version or accepted.evidence_digest != fingerprint
            or accepted.actor_id != auth.actor_id or accepted.owner_epoch != auth.owner_epoch):
        blockers.append("package-not-currently-accepted")
    link = PackagePull.objects.select_related("pull__latest", "pull__repository").filter(
        line__package=package, pull_id=pull_id,
    ).first()
    if (link is None or link.pull.latest is None or link.pull.repository.external_id != entry["repository_id"]
            or link.pull.latest.payload["state"] != "merged"
            or link.pull.latest.payload["merge_commit"] != revision):
        blockers.append("revision-not-accepted-catalog-pull")
    if not entry["check_mode"]:
        blockers.append("check-mode-unsupported")
    if phase == "canary" and canary_acceptance is not None:
        raise PlanConflict("Canary cannot reference another acceptance.")
    now = timezone.now()
    inventory, inventory_status = _latest("inventory", catalog_id, "", now)
    if inventory_status != "current":
        blockers.append("inventory-" + inventory_status)
    inventory_targets = {item["id"]: item for item in inventory.payload["targets"]} if inventory_status == "current" else {}
    projections = []
    for target in sorted(targets):
        item = inventory_targets.get(target)
        probe, status = _latest("probe", catalog_id, target, now)
        state = _state(probe, status, revision)
        if (target == "fixture-prohibited" or item is None or item["ownership"] != "local"
                or inventory_status != "current"):
            blockers.append(target + ":ownership-or-scope")
        if status != "current":
            blockers.append(target + ":probe-" + status)
        elif item is not None:
            expected = "absent" if operation == "install" else "managed"
            install_state = state["current"]["installation_state"]
            allowed_states = ("unavailable",) if operation == "install" else ("activated", "staged")
            if item["component"] != expected or install_state not in allowed_states:
                blockers.append(target + ":component-identity-or-installation")
        projections.append({"target": target, "identity": item["identity"] if item else None,
                            "ownership": item["ownership"] if item else "unknown",
                            "component": item["component"] if item else "unknown", **state})
    arguments = {"package_id": package_id, "pull_id": pull_id, "catalog_id": catalog_id,
                 "targets": sorted(targets), "phase": phase, "operation": operation,
                 "revision": revision}
    if phase == "rollout":
        from .adapter import rollout_gate

        arguments["canary_acceptance"] = canary_acceptance
        if not rollout_gate(canary_acceptance, arguments, entry, digest(values), auth):
            blockers.append("rollout-gated-by-canary-acceptance")
    # Safe fixture vars are retained for exact revalidation, but omitted from previews.
    document = {"schema_version": 1, "arguments": arguments, "variables_digest": digest(values),
                "catalog": entry, "package_version": package.version,
                "package_decision": accepted.pk if accepted else None, "package_evidence": fingerprint,
                "inventory": _reference(inventory, inventory_status), "targets": projections,
                "blockers": sorted(set(blockers)), "actor": auth.actor_id, "owner_epoch": auth.owner_epoch}
    return document, values


def preview(*, actor, **arguments):
    with local_operation(actor=actor, operation="deployment.plan.preview", resource="deployment") as auth:
        document, _ = _proposal(auth=auth, **arguments)
        return {"document": document, "digest": digest(document), "apply_available": False,
                "preview_kind": "fixture-static", "limitations": [
                    "No Ansible check-mode execution or actual diff.",
                    "No external device ownership or admission verified.",
                ]}


def freeze(*, actor, command_id, expected_digest, **arguments):
    if type(command_id) is not UUID:
        raise ConfigurationError("Exact plan command UUID required.")
    with local_operation(actor=actor, operation="deployment.plan.freeze", resource="deployment") as auth:
        document, values = _proposal(auth=auth, **arguments)
        fingerprint = digest(document)
        if expected_digest != fingerprint or document["blockers"]:
            raise PlanConflict("Current eligible preview required.")
        prior = DeploymentPlan.objects.filter(command_id=command_id).first()
        if prior is not None:
            if prior.digest != fingerprint or prior.actor_id != auth.actor_id or prior.owner_epoch != auth.owner_epoch:
                raise PlanConflict("Plan command reused.")
            return prior
        event = publish(event_type="deployment.plan.frozen", producer="deployments",
                        payload={"command_id": str(command_id)})
        return DeploymentPlan.objects.create(
            command_id=command_id, package_id=arguments["package_id"],
            document={"preview": document, "variables": values}, digest=fingerprint,
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch, event=event,
        )


def _plan(plan_id):
    positive(plan_id)
    plan = DeploymentPlan.objects.filter(pk=plan_id).first()
    if plan is None:
        raise PlanConflict("Plan unavailable.")
    return plan


def _stored(plan):
    stored = plan.document["preview"]
    values = plan.document["variables"]
    if (digest(stored) != plan.digest or digest(values) != stored["variables_digest"]
            or stored["arguments"]["package_id"] != plan.package_id
            or stored["actor"] != plan.actor_id or stored["owner_epoch"] != plan.owner_epoch):
        raise PlanConflict("Stored plan integrity mismatch.")
    return stored, values


def _current(plan, auth):
    stored, values = _stored(plan)
    if plan.actor_id != auth.actor_id or plan.owner_epoch != auth.owner_epoch:
        return False
    current, _ = _proposal(auth=auth, **stored["arguments"], extra_vars=values)
    return not current["blockers"] and digest(current) == plan.digest


def approve(*, actor, plan_id, expected_digest):
    with local_operation(actor=actor, operation="deployment.plan.approve", resource=f"deployment-plan:{plan_id}") as auth:
        plan = _plan(plan_id)
        if expected_digest != plan.digest or not _current(plan, auth):
            raise PlanConflict("Plan evidence changed; prepare a new plan.")
        prior = PlanApproval.objects.filter(plan=plan).first()
        if prior is not None:
            return prior
        event = publish(event_type="deployment.plan.approved", producer="deployments",
                        payload={"plan_id": plan.pk})
        return PlanApproval.objects.create(plan=plan, digest=plan.digest, actor_id=auth.actor_id,
                                           owner_epoch=auth.owner_epoch, event=event)


def inspect(*, actor, plan_id):
    with local_operation(actor=actor, operation="deployment.plan.inspect", resource=f"deployment-plan:{plan_id}") as auth:
        plan = _plan(plan_id)
        approval = PlanApproval.objects.filter(plan=plan).first()
        current = _current(plan, auth)
        return {"id": plan.pk, "digest": plan.digest, "preview": plan.document["preview"],
                "current": current, "approved": approval is not None,
                "approval_current": bool(current and approval and approval.digest == plan.digest
                                         and approval.actor_id == auth.actor_id and approval.owner_epoch == auth.owner_epoch),
                "apply_available": False}


def observe_state(*, actor, catalog_id, target, desired_revision):
    _sha(desired_revision)
    catalog(catalog_id)
    if type(target) is not str or target not in TARGETS:
        raise ConfigurationError("Unknown fixture target.")
    with local_operation(actor=actor, operation="deployment.state.inspect", resource=catalog_id):
        row, status = _latest("probe", catalog_id, target, timezone.now())
        return _state(row, status, desired_revision)
