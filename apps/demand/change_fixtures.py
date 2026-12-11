"""Strict read-only fixture PR snapshot contract, not a GitHub API client."""

import re
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from apps.configuration.codec import ConfigurationError, canonical_json, loads

from .contracts import positive

SHA = re.compile(r"[0-9a-f]{40}")
NAME = re.compile(r"[A-Za-z0-9_.:/ -]{1,100}")


def _shape(value, keys):
    if type(value) is not dict or value.keys() != set(keys.split()):
        raise ConfigurationError("Invalid fixture evidence shape.")


def _sha(value):
    if type(value) is not str or SHA.fullmatch(value) is None or value == "0" * 40:
        raise ConfigurationError("Invalid exact commit identity.")


def _stamp(value):
    try:
        if type(value) is not str or not value.endswith("Z"):
            raise ValueError
        stamp = datetime.fromisoformat(value[:-1] + "+00:00")
        if stamp.isoformat().replace("+00:00", "Z") != value:
            raise ValueError
        return stamp
    except ValueError as exc:
        raise ConfigurationError("Invalid evidence timestamp.") from exc


def _names(values):
    if type(values) is not list or len(values) > 64:
        raise ConfigurationError("Invalid check list.")
    if any(type(name) is not str or NAME.fullmatch(name) is None for name in values):
        raise ConfigurationError("Invalid check name.")
    if len(set(values)) != len(values):
        raise ConfigurationError("Duplicate check name.")


def validate(payload):
    canonical_json(payload)
    fields = "repository_id id number head base state merge_commit observed_at complete protection required_checks required_reviews checks reviews"
    if type(payload) is dict and ("draft" in payload or "mergeability" in payload):
        _shape(payload, fields + " draft mergeability")
        if type(payload["draft"]) is not bool or payload["mergeability"] not in ("mergeable", "conflicting", "unknown"):
            raise ConfigurationError("Invalid native mergeability evidence.")
    else:
        _shape(payload, fields)
    for key in ("repository_id", "id", "number"):
        positive(payload[key])
    for key in ("head", "base"):
        _sha(payload[key])
    if payload["state"] not in ("open", "closed", "merged"):
        raise ConfigurationError("Invalid pull state.")
    if payload["state"] == "merged":
        _sha(payload["merge_commit"])
    elif payload["merge_commit"] is not None:
        raise ConfigurationError("Nonmerged PR cannot assert a merge commit.")
    if type(payload["complete"]) is not bool or payload["protection"] not in ("satisfied", "blocked", "unknown"):
        raise ConfigurationError("Invalid native policy evidence.")
    _names(payload["required_checks"])
    count = payload["required_reviews"]
    if type(count) is not int or not 0 <= count <= 20:
        raise ConfigurationError("Invalid required review count.")
    checks, reviews = payload["checks"], payload["reviews"]
    if type(checks) is not list or len(checks) > 64 or type(reviews) is not list or len(reviews) > 64:
        raise ConfigurationError("Evidence exceeds fixture budget.")
    for check in checks:
        _shape(check, "name head base conclusion")
        _sha(check["head"])
        _sha(check["base"])
        if check["conclusion"] not in ("success", "failure", "pending", "cancelled", "skipped", "unknown"):
            raise ConfigurationError("Invalid check conclusion.")
    _names([check["name"] for check in checks])
    reviewers = set()
    for review in reviews:
        _shape(review, "reviewer_id head base decision")
        reviewer = positive(review["reviewer_id"])
        _sha(review["head"])
        _sha(review["base"])
        if reviewer in reviewers or review["decision"] not in ("approved", "changes_requested", "dismissed", "commented"):
            raise ConfigurationError("Invalid or duplicate native review.")
        reviewers.add(reviewer)
    return _stamp(payload["observed_at"])


@dataclass(frozen=True)
class FixturePull:
    """Trusted source-owned fixture; no credentials or remote effects."""

    delivery_id: UUID
    document: str

    def read(self):
        if type(self.delivery_id) is not UUID:
            raise ConfigurationError("Exact fixture delivery ID required.")
        payload = loads(self.document)
        stamp = validate(payload)
        return self.delivery_id, payload, stamp


def blockers(payload):
    """Conservative local policy, never a replacement for native admission."""
    reasons = []
    if not payload["complete"]:
        reasons.append("incomplete")
    if payload["protection"] != "satisfied":
        reasons.append("native-protection")
    if payload["state"] == "closed":
        reasons.append("closed-unmerged")
    def exact(item):
        return item["head"] == payload["head"] and item["base"] == payload["base"]

    checks = {row["name"]: row for row in payload["checks"]}
    for name in payload["required_checks"]:
        row = checks.get(name)
        if row is None or not exact(row) or row["conclusion"] != "success":
            reasons.append("required-check:" + name)
    # A failed observed check is not silently ignored by this fixture policy.
    if any(not exact(row) or row["conclusion"] != "success" for row in payload["checks"]):
        reasons.append("check-evidence")
    reviews = payload["reviews"]
    if any(not exact(row) or row["decision"] == "changes_requested" for row in reviews):
        reasons.append("review-evidence")
    if sum(exact(row) and row["decision"] == "approved" for row in reviews) < payload["required_reviews"]:
        reasons.append("required-reviews")
    return reasons
