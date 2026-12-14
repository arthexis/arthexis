"""Shared live work scope for local owner-governed operations.

Fixture-only PR observations and historical accepted receipts are not live
GitHub authority. Only operations touching current live references use this
boundary; unrelated local writes remain local.
"""
from . import github_work, models


def linked_repositories(links):
    """Resolve typed issue/PR references without broad repository scans."""
    ids = set()
    for kind, model, relation in (
            ("issue", models.Issue, "repository_id"),
            ("pull", models.PullRequest, "repository_id"),
            ("pull_observation", models.PullObservation, "pull__repository_id")):
        targets = {entry["target_id"] for entry in links if entry["kind"] == kind}
        ids.update(model.objects.filter(pk__in=targets).values_list(relation, flat=True))
    packages = {entry["target_id"] for entry in links if entry["kind"] == "package"}
    ids.update(models.PackagePull.objects.filter(line__package_id__in=packages)
               .values_list("pull__repository_id", flat=True))
    return ids


def strategy_scope(key, revision, links=()):
    """Include replaced references, not merely additions."""
    latest = models.StrategicLinkSet.objects.filter(
        revision__item__key=key, revision__number=revision).order_by("-number").first()
    existing = list(latest.links.values("kind", "target_id")) if latest else []
    return linked_repositories([*existing, *links])


def demand_scope(demand_id):
    return set(models.IssueLink.objects.filter(demand_id=demand_id)
               .values_list("issue__repository_id", flat=True))


def operation_scope(operation, arguments):
    if operation == "arthexis_strategy_links_replace":
        return strategy_scope(arguments["key"], arguments["revision"], arguments["links"])
    if operation == "arthexis_strategy_accept":
        return strategy_scope(arguments["key"], arguments["revision"])
    if operation == "arthexis_feedback_triage" and arguments["issue_id"] is not None:
        return set(models.Issue.objects.filter(pk=arguments["issue_id"]).values_list("repository_id", flat=True))
    return set()


def prepare(actor, operation, arguments, phase):
    github_work.prepare(actor=actor, repository_ids=operation_scope(operation, arguments),
                        key=f"{phase}:{arguments['command_id']}")


def evidence(operation, arguments):
    return github_work.evidence(operation_scope(operation, arguments))
