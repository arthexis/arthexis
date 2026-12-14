"""Product release catalog; declarations and observations never authorize effects."""

import re
from uuid import UUID

from apps.configuration.codec import ConfigurationError, digest
from apps.deployments.models import DeploymentDecision, DeploymentPlan
from apps.deployments.services import observe_state
from apps.governance.services import GovernanceConflict, local_operation

from .change_fixtures import _sha, validate
from .models import (
    IssueLink, PackageDecision, Product, ProductRelease, ProductRevision, PullObservation,
    ReleaseArtifact, ReleaseInstallation, RepositoryRetirement,
)
from .products import _int, _key

VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,79}")
HASH = re.compile(r"[0-9a-f]{64}")


def _command(command_id):
    if type(command_id) is not UUID:
        raise ConfigurationError("Exact command UUID required.")


def _receipt(model, command_id, fingerprint, authority):
    row = model.objects.filter(command_id=command_id).first()
    if row and (row.digest != fingerprint or row.actor_id != authority.actor_id
                or row.owner_epoch != authority.owner_epoch):
        raise GovernanceConflict("Command identity is bound to different evidence or authority.")
    return row


def _artifact_document(items):
    if type(items) is not list or not 1 <= len(items) <= 200:
        raise ConfigurationError("Bounded artifact list required.")
    result = {}
    for item in items:
        if type(item) is not dict or item.keys() != {
            "component", "key", "sha256", "source_revision", "package_decision_id", "pull_observation_id"
        }:
            raise ConfigurationError("Invalid artifact declaration.")
        identity = (_key(item["component"]), _key(item["key"]))
        if identity in result or type(item["sha256"]) is not str or not HASH.fullmatch(item["sha256"]):
            raise ConfigurationError("Invalid or duplicate artifact identity.")
        _sha(item["source_revision"])
        _int(item["package_decision_id"])
        _int(item["pull_observation_id"])
        result[identity] = item
    return [result[key] for key in sorted(result)]


def _lineage(component, item):
    decision = PackageDecision.objects.filter(pk=item["package_decision_id"], kind="accepted").first()
    observation = PullObservation.objects.select_related("pull__repository").filter(
        pk=item["pull_observation_id"], result="current",
    ).first()
    if decision is None or observation is None:
        raise ConfigurationError("Accepted package and exact pull observation required.")
    evidence = decision.evidence
    payload = observation.payload
    pull = observation.pull
    if (digest(evidence) != decision.evidence_digest or evidence["package_id"] != decision.package_id
            or evidence["demand_id"] != decision.package.demand_id
            or digest(payload) != observation.digest or validate(payload) != observation.source_time
            or pull.repository_id != component.repository_id or payload["repository_id"] != pull.repository.external_id
            or payload["id"] != pull.external_id or payload["number"] != pull.number
            or payload["state"] != "merged" or payload["merge_commit"] != item["source_revision"]):
        raise ConfigurationError("Source evidence identity or digest mismatch.")
    if not any(
        p["id"] == pull.pk and p["repository"] == component.repository_id
        and p["observation"] == observation.pk and p["digest"] == observation.digest
        and p["state"] == "merged" and p["merge_commit"] == item["source_revision"]
        for line in evidence["lines"] for p in line["pulls"]
    ):
        raise ConfigurationError("Artifact source not included in accepted package evidence.")


def _describe(release):
    return {
        "release_id": release.pk, "product_id": release.product_id,
        "product_revision_id": release.revision_id, "version": release.version,
        "digest": release.digest, "owner_epoch": release.owner_epoch,
        "artifact_evidence": "declared_digest_not_binary_verification",
        "artifacts": list(release.artifacts.order_by("component__key", "key").values(
            "id", "component_id", "component__key", "key", "sha256", "source_revision",
            "package_decision_id", "pull_observation_id",
        )),
    }


def declare(*, actor, key, expected_revision, version, command_id, artifacts):
    """Declare an immutable release pinned to exact accepted package/source evidence."""
    _key(key)
    _int(expected_revision)
    _command(command_id)
    if type(version) is not str or VERSION.fullmatch(version) is None:
        raise ConfigurationError("Invalid version identifier.")
    items = _artifact_document(artifacts)
    fingerprint = digest({"key": key, "expected_revision": expected_revision,
                          "version": version, "artifacts": items})
    with local_operation(actor=actor, operation="product.release.declare", resource=f"product:{key}") as auth:
        prior = _receipt(ProductRelease, command_id, fingerprint, auth)
        if prior:
            return _describe(prior)
        revision = ProductRevision.objects.filter(product__key=key).order_by("-number").first()
        if revision is None or revision.number != expected_revision or revision.lifecycle == "retired":
            raise GovernanceConflict("Current nonretired catalog revision required.")
        if ProductRelease.objects.filter(product=revision.product, version=version).exists():
            raise GovernanceConflict("Release identity already declared.")
        components = {row.key: row for row in revision.components.all()}
        if {item["component"] for item in items} != components.keys():
            raise ConfigurationError("Exact artifact coverage for every catalog component required.")
        for item in items:
            _lineage(components[item["component"]], item)
        release = ProductRelease.objects.create(
            product=revision.product, revision=revision, version=version, command_id=command_id,
            digest=fingerprint, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch,
        )
        for item in items:
            values = {k: v for k, v in item.items() if k != "component"}
            ReleaseArtifact.objects.create(release=release, component=components[item["component"]], **values)
        return _describe(release)


def describe(*, actor, release_id):
    """Read immutable release evidence; no claim of publication or installation."""
    _int(release_id)
    with local_operation(actor=actor, operation="product.release.describe", resource=f"release:{release_id}"):
        row = ProductRelease.objects.filter(pk=release_id).first()
        if row is None:
            raise ConfigurationError("Unknown release.")
        return _describe(row)


def link_installation(*, actor, artifact_id, plan_id, target, command_id):
    """Record intended installation from an existing exact plan, without approving it."""
    _int(artifact_id)
    _int(plan_id)
    _command(command_id)
    if type(target) is not str or not 1 <= len(target) <= 80:
        raise ConfigurationError("Invalid target.")
    fingerprint = digest({"artifact_id": artifact_id, "plan_id": plan_id, "target": target})
    with local_operation(actor=actor, operation="product.installation.link", resource=f"artifact:{artifact_id}") as auth:
        prior = _receipt(ReleaseInstallation, command_id, fingerprint, auth)
        if prior:
            return prior.pk
        artifact = ReleaseArtifact.objects.select_related("package_decision", "pull_observation", "component__repository").filter(pk=artifact_id).first()
        plan = DeploymentPlan.objects.filter(pk=plan_id).first()
        if artifact is None or plan is None:
            raise ConfigurationError("Unknown artifact or plan.")
        if (artifact.component.repository.status == "retired"
                or RepositoryRetirement.objects.filter(repository=artifact.component.repository).exists()):
            raise GovernanceConflict("Retiring or retired repository cannot receive new installation assignments.")
        preview = plan.document["preview"]
        args = preview["arguments"]
        if (digest(preview) != plan.digest or digest(plan.document["variables"]) != preview["variables_digest"]
                or preview["actor"] != plan.actor_id or preview["owner_epoch"] != plan.owner_epoch
                or args["package_id"] != plan.package_id or preview["blockers"]
                or plan.package_id != artifact.package_decision.package_id
                or preview["package_decision"] != artifact.package_decision_id
                or preview["package_evidence"] != artifact.package_decision.evidence_digest
                or args["pull_id"] != artifact.pull_observation.pull_id
                or args["revision"] != artifact.source_revision
                or preview["catalog"]["repository_id"] != artifact.component.repository.external_id
                or target not in args["targets"]):
            raise ConfigurationError("Plan does not match exact artifact evidence.")
        if ReleaseInstallation.objects.filter(artifact=artifact, plan=plan, target=target).exists():
            raise GovernanceConflict("Installation link already exists.")
        row = ReleaseInstallation.objects.create(
            artifact=artifact, plan=plan, target=target, command_id=command_id,
            digest=fingerprint, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch,
        )
        return row.pk


def installation(*, actor, installation_id):
    """Compare intended source with current provider fixture evidence, not artifact hash."""
    _int(installation_id)
    with local_operation(actor=actor, operation="product.installation.describe", resource=f"installation:{installation_id}"):
        row = ReleaseInstallation.objects.select_related("artifact", "plan").filter(pk=installation_id).first()
        if row is None:
            raise ConfigurationError("Unknown installation.")
        args = row.plan.document["preview"]["arguments"]
        state = observe_state(actor=actor, catalog_id=args["catalog_id"],
                              target=row.target, desired_revision=row.artifact.source_revision)
        return {"installation_id": row.pk, "artifact_id": row.artifact_id,
                "plan_id": row.plan_id, "target": row.target,
                "artifact_digest_verified": False, "provider": "fixture", **state}


def lineage(*, actor, artifact_id, after_issue_id=0, limit=50):
    """Bounded traversal from accepted artifact evidence to current issue links."""
    _int(artifact_id)
    _int(after_issue_id, minimum=0)
    _int(limit, maximum=100)
    with local_operation(actor=actor, operation="product.artifact.lineage", resource=f"artifact:{artifact_id}"):
        row = ReleaseArtifact.objects.select_related("package_decision__package", "pull_observation").filter(pk=artifact_id).first()
        if row is None:
            raise ConfigurationError("Unknown artifact.")
        package = row.package_decision.package
        issues = list(IssueLink.objects.filter(demand_id=package.demand_id, issue_id__gt=after_issue_id)
                      .order_by("issue_id").values_list("issue_id", flat=True)[:limit + 1])
        return {"artifact_id": row.pk, "package_id": package.pk, "package_decision_id": row.package_decision_id,
                "demand_id": package.demand_id, "pull_id": row.pull_observation.pull_id,
                "pull_observation_id": row.pull_observation_id, "issue_link_scope": "current_demand_links",
                "issue_ids": issues[:limit], "next_cursor": issues[limit - 1] if len(issues) > limit else None}


def list_releases(*, actor, key, after_id=0, limit=50):
    """Enumerate declared releases, including historical catalog revisions."""
    _key(key)
    _int(after_id, minimum=0)
    _int(limit, maximum=100)
    with local_operation(actor=actor, operation="product.release.list", resource=f"product:{key}"):
        if not Product.objects.filter(key=key).exists():
            raise ConfigurationError("Unknown product.")
        rows = list(ProductRelease.objects.filter(product__key=key, pk__gt=after_id)
                    .order_by("pk").values("id", "version", "revision_id", "digest")[:limit + 1])
        return {"releases": rows[:limit], "next_cursor": rows[limit - 1]["id"] if len(rows) > limit else None}


def list_installations(*, actor, release_id, after_id=0, limit=50):
    """Enumerate intended installations, not verified runtime deployments."""
    _int(release_id)
    _int(after_id, minimum=0)
    _int(limit, maximum=100)
    with local_operation(actor=actor, operation="product.installation.list", resource=f"release:{release_id}"):
        if not ProductRelease.objects.filter(pk=release_id).exists():
            raise ConfigurationError("Unknown release.")
        rows = list(ReleaseInstallation.objects.filter(artifact__release_id=release_id, pk__gt=after_id)
                    .order_by("pk").values("id", "artifact_id", "plan_id", "target")[:limit + 1])
        return {"installations": rows[:limit],
                "next_cursor": rows[limit - 1]["id"] if len(rows) > limit else None}


def historical_lineage(*, actor, artifact_id, after_link_id=0, limit=50):
    """Show immutable acceptance-time link membership, not current issue contents."""
    _int(artifact_id)
    _int(after_link_id, minimum=0)
    _int(limit, maximum=100)
    with local_operation(actor=actor, operation="product.artifact.history", resource=f"artifact:{artifact_id}"):
        row = ReleaseArtifact.objects.select_related("package_decision__package", "pull_observation", "component").filter(pk=artifact_id).first()
        if row is None:
            raise ConfigurationError("Unknown artifact.")
        decision = row.package_decision
        _lineage(row.component, {"package_decision_id": decision.pk,
                                "pull_observation_id": row.pull_observation_id,
                                "source_revision": row.source_revision})
        links = list(IssueLink.objects.filter(demand_id=decision.package.demand_id,
                     created_at__lte=decision.created_at, pk__gt=after_link_id).order_by("pk")
                     .values("id", "issue_id")[:limit + 1])
        return {"artifact_id": row.pk, "package_id": decision.package_id,
                "package_decision_id": decision.pk, "package_evidence_digest": decision.evidence_digest,
                "accepted_at": decision.created_at.isoformat(), "demand_id": decision.package.demand_id,
                "pull_observation_id": row.pull_observation_id, "pull_digest": row.pull_observation.digest,
                "issue_link_scope": "immutable_links_at_package_acceptance_not_issue_state",
                "issue_links": links[:limit],
                "next_cursor": links[limit - 1]["id"] if len(links) > limit else None}


def deployment_history(*, actor, installation_id, after_id=0, limit=50):
    """Read exact target decisions from existing immutable deployment evidence."""
    _int(installation_id)
    _int(after_id, minimum=0)
    _int(limit, maximum=100)
    with local_operation(actor=actor, operation="product.installation.history", resource=f"installation:{installation_id}"):
        row = ReleaseInstallation.objects.select_related("artifact", "plan").filter(pk=installation_id).first()
        if row is None:
            raise ConfigurationError("Unknown installation.")
        rows = list(DeploymentDecision.objects.filter(plan_id=row.plan_id,
                    evidence__target=row.target, pk__gt=after_id).order_by("pk")[:limit + 1])
        entries = []
        for decision in rows[:limit]:
            if digest(decision.evidence) != decision.digest:
                raise GovernanceConflict("Deployment decision integrity mismatch.")
            entries.append({"id": decision.pk, "execution_id": decision.execution_id,
                            "kind": decision.kind, "digest": decision.digest,
                            "revision": decision.evidence["revision"],
                            "matches_artifact_source": decision.evidence["revision"] == row.artifact.source_revision,
                            "created_at": decision.created_at.isoformat()})
        return {"installation_id": row.pk, "plan_id": row.plan_id,
                "plan_digest": row.plan.digest, "target": row.target,
                "decisions": entries, "next_cursor": rows[limit - 1].pk if len(rows) > limit else None}
