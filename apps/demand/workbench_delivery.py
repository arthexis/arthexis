"""Bounded projections of owner-imported exact PR checks and governed release evidence."""
from django.db.models import OuterRef, Subquery

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict
from . import github_work, pull_handoff, release_train_drive, release_trains
from .models import ReleaseTrainInspection
from .repository_activity import _date

INSPECTION_LIMIT = 64
DELIVERY_LIMIT = 8
BINDING_LIMIT = 4

_NEXT = {
    "reconcile_existing_effect": "Reconcile recorded native effect",
    "review_new_manifest": "Review changed source revision",
    "review_native_failure": "Review recorded native failure",
    "refresh_or_review_evidence": "Refresh or review source evidence",
    "reconcile_native_deployment": "Reconcile deployment receipt",
    "verify_runtime_activation": "Verify runtime activation",
    "verify_native_merge_admission": "Review native merge admission",
    "verify_dependencies": "Review dependency evidence",
    "activation_observed": "Activation observed; review acceptance",
}


def _identity(component):
    return (component["repository"].lower(), component["repository_id"],
            component["pull_id"], component["number"])


def _inspection_checks(epoch):
    """Latest inspection per train only; bounded historical discovery, not live CI."""
    latest = ReleaseTrainInspection.objects.filter(train_id=OuterRef("train_id"),
        owner_epoch=epoch).order_by("-pk")
    rows = list(ReleaseTrainInspection.objects.filter(owner_epoch=epoch, train__owner_epoch=epoch,
        pk=Subquery(latest.values("pk")[:1])).select_related("train").order_by("-pk")[:INSPECTION_LIMIT+1])
    checks = {}
    for row in rows[:INSPECTION_LIMIT]:
        try:
            train = row.train
            if (digest(train.manifest) != train.digest or train.manifest != release_trains.manifest(train.manifest)
                    or digest(row.document) != row.digest or row.document["manifest_digest"] != train.digest):
                raise ConfigurationError("Release evidence integrity mismatch.")
            components = {item["key"]: item for item in train.manifest["components"]}
            evidence = release_trains._ci_evidence(
                [item["check_evidence"] for item in row.document["components"] if item["check_evidence"]],
                components)
            for key, ci in evidence.items():
                # Scope by frozen component AND revision; a check imported
                # against a moved manifest cannot upgrade that PR to green.
                component = components[key]
                if (ci["head"], ci["base"]) == (component["head"], component["base"]):
                    checks.setdefault(_identity(component), []).append(ci)
        except (ConfigurationError, GovernanceConflict, KeyError, TypeError, ValueError):
            continue
    return checks, len(rows) > INSPECTION_LIMIT


def _check_status(pull, evidence, now):
    """Separate exact-revision reported checks from native merge authority."""
    projection = pull["projection"] or {}
    exact = [ci for ci in evidence if (ci["head"], ci["base"]) ==
             (projection.get("head"), projection.get("base"))]
    result = {"check_status": "No exact check observation", "check_observed_at": None,
              "review_action": "Review pull request", "ci": "unknown"}
    if not exact:
        if evidence:
            result.update(check_status="Checks belong to another revision", ci="revision_changed",
                          review_action="Refresh exact-head checks")
        return result
    newest = max(_date(ci["captured_at"]) for ci in exact)
    selected = [ci for ci in exact if _date(ci["captured_at"]) == newest]
    result["check_observed_at"] = newest
    if newest > now or now-newest > github_work.MAX_AGE:
        result.update(check_status="Exact check observation stale", ci="stale",
                      review_action="Refresh exact-head checks")
        return result
    # Same capture time but different content is not a basis for a green claim.
    # Component keys can differ between independent manifests of the same PR.
    fingerprints = {digest({k: v for k, v in ci.items() if k != "key"}) for ci in selected}
    if len(fingerprints) != 1:
        result.update(check_status="Conflicting exact check observations", ci="conflict",
                      review_action="Reconcile check evidence")
        return result
    ci = selected[0]
    checks = {check["name"]: check for check in ci["checks"]}
    exact_checks = bool(checks) and all(check["head"] == projection.get("head") for check in checks.values())
    required = set(ci["required_checks"])
    outcomes = {check["conclusion"] for check in checks.values()}
    if not exact_checks:
        result.update(check_status="Incomplete or mismatched check coverage", ci="incomplete",
                      review_action="Review exact-head checks")
    elif outcomes & {"failure", "cancelled"}:
        result.update(check_status="Reported CI failure or cancellation", ci="failed",
                      review_action="Review failing checks")
    elif "pending" in outcomes:
        result.update(check_status="Reported CI pending", ci="pending",
                      review_action="Inspect pending checks")
    elif ci["complete"] and required.issubset(checks) and outcomes == {"success"}:
        result.update(check_status="Reported exact-head/base green", ci="reported_green",
                      review_action=("Review native merge admission" if
                          now-github_work.MAX_AGE <= pull["observed_at"] <= now
                          else "Refresh native PR projection"))
    else:
        result.update(check_status="Incomplete or unknown check coverage", ci="incomplete",
                      review_action="Review required checks")
    return result


def _deliveries(epoch, ongoing):
    """Current binding advisory, including correlated deployment and runtime evidence.

    Only the displayed ongoing population is examined; no inspection or effect is written.
    """
    result, inspected, truncated, unavailable = [], 0, False, False
    seen = set()
    for drive in ongoing:
        try:
            story, links = release_train_drive._current_story_links(drive["story_revision_id"], epoch)
            binding = release_train_drive.resolve(story, links, epoch)
        except (ConfigurationError, GovernanceConflict):
            continue
        if binding is None or binding.pk in seen:
            continue
        seen.add(binding.pk)
        if inspected >= BINDING_LIMIT:
            truncated = True
            break
        inspected += 1
        try:
            advisory = release_train_drive.advisory(binding)
        except (ConfigurationError, GovernanceConflict):
            unavailable = True
            continue
        for component in advisory["components"]:
            if len(result) >= DELIVERY_LIMIT:
                truncated = True
                break
            step = component["next_step"]
            result.append({
                "train": advisory["train_key"], "component": component["key"],
                "repository": component["repository"], "number": component["number"],
                "drive_id": drive["drive_id"], "source": component["source"],
                "ci": component["ci"].replace("_", " "), "reason": _NEXT.get(step, "Review recorded delivery evidence"),
                "blockers": component["blockers"], "activation_verified": component["activation_verified"],
            })
    return result, truncated, unavailable


def annotate_pulls(*, epoch, now, pulls):
    """Use identical evidence and intent policy on the queue and the direct review page."""
    checks, truncated = _inspection_checks(epoch) if pulls else ({}, False)
    for pull in pulls:
        identity = (pull["repository"], pull["repository_id"], pull["external_id"], pull["number"])
        pull.update(_check_status(pull, checks.get(identity, []), now))
        pull["pr_actions"] = pull_handoff.actions(pull)
    return truncated


def overview(*, epoch, now, ongoing, pulls):
    """Annotate only selected in-scope PRs and bounded current release bindings."""
    check_truncated = annotate_pulls(epoch=epoch, now=now, pulls=pulls)
    deliveries, delivery_truncated, delivery_unavailable = _deliveries(epoch, ongoing)
    return {"delivery": deliveries, "delivery_truncated": delivery_truncated,
            "check_truncated": check_truncated, "delivery_unavailable": delivery_unavailable}
