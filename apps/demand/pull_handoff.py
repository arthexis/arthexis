"""Build advisory Chat prompts for owner-selected, recorded open PR revisions."""
import re

from apps.configuration.codec import ConfigurationError

_ACTIONS = {
    "review": ("Review PR", "Review the exact recorded PR revision, its diff and tests. "
               "Report findings and recommended next steps. Do not modify or merge the PR."),
    "ci": ("Inspect CI / fix failures", "Inspect native CI on the exact recorded head and required checks. "
           "If failures are confirmed, diagnose and make focused source or test corrections using the existing "
           "PR branch and normal source process, then verify CI on the resulting exact head. "
           "Do not merge or deploy as part of this action."),
    "merge": ("Merge when ready / supervise deployment", "Review the PR and merge only if the exact current "
              "head passes all required CI and native merge admission, including draft, review, branch and "
              "repository rules. If checks are pending, wait or report the blocker; do not bypass them. "
              "After an admitted merge, supervise only the ordinary configured deployment, if applicable. "
              "Reconcile the canonical native receipt, independently verify runtime activation and operational "
              "acceptance; close related issues only after acceptance. Do not manually redeploy."),
}


def _valid_projection(pull):
    projection = pull["projection"]
    return (isinstance(projection, dict)
            and projection.get("state") == "open"
            and projection.get("id") == pull["external_id"]
            and projection.get("number") == pull["number"]
            and all(isinstance(projection.get(key), str) and
                    re.fullmatch(r"[0-9a-f]{40}", projection[key])
                    for key in ("head", "base")))


def actions(pull):
    """An action is an intent selection, not a grant or native readiness claim."""
    if not _valid_projection(pull):
        return []
    result = [{"key": "review", "label": _ACTIONS["review"][0]}]
    ci = pull["ci"]
    if ci != "reported_green":
        result.append({"key": "ci", "label": "Investigate / fix CI" if ci == "failed"
                       else _ACTIONS["ci"][0]})
    if ci != "failed":
        result.append({"key": "merge", "label": _ACTIONS["merge"][0]})
    return result


def prompt(pull, action):
    """Only allow an action currently offered by the same projection policy."""
    offered = {item["key"]: item["label"] for item in actions(pull)}
    if action not in offered:
        raise ConfigurationError("PR action is unavailable.")
    projection = pull["projection"]
    return (
        f'{offered[action]} for {pull["repository"]} PR #{pull["number"]}.\n'
        f'PR URL: {pull["url"]}\n'
        f'Recorded repository ID: {pull["repository_id"]}; PR ID: {pull["external_id"]}.\n'
        f'Recorded head: {projection["head"]}; base: {projection["base"]}.\n'
        f'PR observation: {pull["observed_at"].isoformat()}.\n'
        f'Recorded check status: {pull["check_status"]}.\n\n'
        'First read the current native GitHub PR identity, open state, head and base. '
        'This Workbench observation is not live authority. If identity, state, head or base changed, '
        'stop and report the change for a fresh review rather than relying on old evidence. '
        'Check for an existing governed Drive or release binding and continue it when applicable; '
        'preserve its checkpoint history and use native release admission. '
        'This prompt alone is not a Drive checkpoint, approval or execution receipt.\n\n'
        + _ACTIONS[action][1]
    )
