"""Fixture-only matching: no database or external provider access."""
from apps.demand.mausoleum_contract import applicable_warnings


def entry(key="repo-wide-reservation", priority=1):
    return {"key": key, "aliases": ["only one job per repo"], "priority": priority,
            "epitaph": "Keep duplicate exclusion, not unrelated blocking.",
            "decision": "Reserve the repository.", "accomplished": "Avoided duplicate work.",
            "why": "Independent work was blocked.", "reconsider": "Shared resource.",
            "evidence": ["https://github.com/arthexis/gway-agent-ops/pull/217"]}


def match(entries=None, labels=None, context=None, dismissed=()):
    return applicable_warnings(
        entries=[entry()] if entries is None else entries,
        decision_labels=["only one job per repo"] if labels is None else labels,
        proposal_context={"resource": "repository"} if context is None else context,
        dismissed=dismissed,
    )


def test_explicit_alias_not_repository_or_issue_level():
    assert len(match(labels=[" ONLY one job per repo "])) == 1
    assert match(labels=["gway-agent-ops", "issue-level locking"]) == []


def test_dismissal_is_bound_to_context_and_entry():
    token = match()[0]["dismissal_token"]
    assert match(dismissed=[token]) == []
    assert match(context={"resource": "deployment"}, dismissed=[token])
    assert match(entries=[dict(entry(), why="Updated evidence")], dismissed=[token])


def test_priority_limit_and_empty_authorized_collection():
    rows = [entry("a", 1), entry("c", 2), entry("b", 2)]
    assert [row["entry"]["key"] for row in match(entries=rows)] == ["b", "c"]
    assert match(entries=[]) == []


def test_output_is_detached_from_curated_entry():
    original = entry()
    match(entries=[original])[0]["entry"]["evidence"].clear()
    assert original["evidence"]
