"""Resolve current live work references, not historical receipts or fixture authority."""
from apps.configuration.codec import ConfigurationError
from . import github_work, models


def _add(scope, rows, kind):
    for repo, native in rows:
        scope.setdefault(repo, {"issues": set(), "pulls": set()})[kind].add(native)


def _demand_issues(scope, ids):
    _add(scope, models.IssueLink.objects.filter(demand_id__in=ids)
         .values_list("issue__repository_id", "issue__external_id"), "issues")


def linked_repositories(links):
    scope = {}
    for kind, model, repo, native, category in (
            ("issue", models.Issue, "repository_id", "external_id", "issues"),
            ("pull", models.PullRequest, "repository_id", "external_id", "pulls"),
            ("pull_observation", models.PullObservation, "pull__repository_id", "pull__external_id", "pulls")):
        ids = {entry["target_id"] for entry in links if entry["kind"] == kind}
        _add(scope, model.objects.filter(pk__in=ids).values_list(repo, native), category)
    packages = {entry["target_id"] for entry in links if entry["kind"] == "package"}
    slices = {entry["target_id"] for entry in links if entry["kind"] == "slice"}
    _add(scope, models.PackagePull.objects.filter(line__package_id__in=packages)
         .values_list("pull__repository_id", "pull__external_id"), "pulls")
    _add(scope, models.PackagePull.objects.filter(line_id__in=slices)
         .values_list("pull__repository_id", "pull__external_id"), "pulls")
    demands = {entry["target_id"] for entry in links if entry["kind"] == "demand"}
    demands.update(models.Package.objects.filter(pk__in=packages).values_list("demand_id", flat=True))
    _demand_issues(scope, demands)
    return scope


def strategy_scope(key, revision, links=(), link_revision=None):
    """Include the exact replaced link set, so retry scope does not move."""
    rows = models.StrategicLinkSet.objects.filter(revision__item__key=key, revision__number=revision)
    if link_revision is not None:
        rows = rows.filter(number=link_revision)
    prior = rows.order_by("-number").first()
    existing = list(prior.links.values("kind", "target_id")) if prior else []
    return linked_repositories([*existing, *links])


def acceptance_scope(key, revision, link_revision):
    """Include current prerequisite link sets consumed by recursive acceptance."""
    root = models.StrategicLinkSet.objects.filter(
        revision__item__key=key, revision__number=revision, number=link_revision).first()
    pending, seen, links = ([root] if root else []), set(), []
    while pending:
        link_set = pending.pop()
        if link_set.pk in seen:
            continue
        seen.add(link_set.pk)
        if len(seen) > 200:
            raise ConfigurationError("Prerequisite work scope exceeds graph budget.")
        current = list(link_set.links.values("kind", "target_id")[:101])
        if len(current) > 100:
            raise ConfigurationError("Strategic link scope exceeds budget.")
        links.extend(current)
        for entry in current:
            if entry["kind"] == "prerequisite":
                other = models.StrategicLinkSet.objects.filter(
                    revision_id=entry["target_id"]).order_by("-number").first()
                if other:
                    pending.append(other)
    scope = linked_repositories(links)
    if sum(len(value["issues"]) + len(value["pulls"]) for value in scope.values()) > 200:
        raise ConfigurationError("Acceptance work scope exceeds budget.")
    return scope


def demand_scope(demand_id):
    scope = {}
    _demand_issues(scope, [demand_id])
    return scope


def issue_scope(issue_id, demand_id=None):
    scope = demand_scope(demand_id) if demand_id else {}
    _add(scope, models.Issue.objects.filter(pk=issue_id).values_list("repository_id", "external_id"), "issues")
    return scope


# Every owner-approved product write must be explicitly classified.
LIVE_WORK_WRITES = frozenset({
    "arthexis_strategy_links_replace", "arthexis_strategy_accept", "arthexis_feedback_triage",
})
LOCAL_OR_HISTORICAL_WRITES = frozenset({
    "arthexis_product_revise", "arthexis_release_declare", "arthexis_installation_link",
    "arthexis_support_revise", "arthexis_strategy_revise",
    "arthexis_dependency_capture", "arthexis_dependency_incremental",
    "arthexis_portfolio_policy_revise", "arthexis_portfolio_policy_revise_visual",
    "arthexis_portfolio_policy_revise_regions", "arthexis_portfolio_capture",
    "arthexis_portfolio_effort_revise", "arthexis_portfolio_census_append",
    "arthexis_portfolio_census_append_identities", "arthexis_feedback_submit_manual",
    "arthexis_feedback_erase_text", "arthexis_energy_purchase_record",
    "arthexis_energy_reversal_record", "arthexis_energy_consumption_record",
})


def operation_scope(operation, arguments):
    if operation == "arthexis_strategy_links_replace":
        return strategy_scope(arguments["key"], arguments["revision"], arguments["links"],
                              arguments["expected_link_revision"])
    if operation == "arthexis_strategy_accept":
        return acceptance_scope(arguments["key"], arguments["revision"], arguments["link_revision"])
    if operation == "arthexis_feedback_triage":
        return issue_scope(arguments["issue_id"], arguments["demand_id"])
    if operation in LOCAL_OR_HISTORICAL_WRITES:
        return {}
    raise ConfigurationError("Unclassified work admission operation.")


def prepare(actor, operation, arguments, phase):
    github_work.prepare(actor=actor, repository_ids=operation_scope(operation, arguments),
                        key=f"{phase}:{arguments['command_id']}")


def evidence(operation, arguments, *, phase=None):
    key = f"{phase}:{arguments['command_id']}" if phase else None
    return github_work.evidence(operation_scope(operation, arguments), key=key)
