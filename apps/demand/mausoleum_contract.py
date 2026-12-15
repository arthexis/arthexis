"""Pure advisory matching; callers supply only authorized entries and context.

No persistence, authorization decisions, external calls or dispatch.
"""
from copy import deepcopy
import re
from apps.configuration.codec import ConfigurationError, digest

MAX_WARNINGS = 2


def _label(value):
    if type(value) is not str or not value.strip() or len(value) > 160:
        raise ConfigurationError("Invalid decision label.")
    return " ".join(value.casefold().split())


def bounded_text(value, maximum, *, optional=False):
    if (type(value) is not str or len(value) > maximum or value != value.strip()
            or (not optional and not value) or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ConfigurationError("Invalid Mausoleum text.")
    return value


def normalize_entry(entry):
    if type(entry) is not dict or set(entry) != {
        "key", "aliases", "priority", "epitaph", "decision", "accomplished",
        "why", "reconsider", "evidence"
    }:
        raise ConfigurationError("Invalid epitaph fields.")
    key = entry["key"]
    if type(key) is not str or not re.fullmatch(r"[a-z0-9-]{1,80}", key):
        raise ConfigurationError("Invalid epitaph key.")
    if type(entry["priority"]) is not int or not 0 <= entry["priority"] <= 100:
        raise ConfigurationError("Invalid epitaph priority.")
    aliases = entry["aliases"]
    if type(aliases) is not list or len(aliases) > 16:
        raise ConfigurationError("Invalid epitaph aliases.")
    evidence = entry["evidence"]
    if type(evidence) is not list or not 1 <= len(evidence) <= 8:
        raise ConfigurationError("Evidence links required.")
    for link in evidence:
        if type(link) is not str or len(link) > 320 or not re.fullmatch(
            r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/(?:issues|pull)/[1-9][0-9]*(?:#issuecomment-[0-9]+)?", link
        ):
            raise ConfigurationError("Evidence must be an explicit GitHub issue or PR link.")
    result = deepcopy(entry)
    result["aliases"] = sorted({_label(alias) for alias in aliases})
    for field in ("epitaph", "decision", "accomplished", "why", "reconsider"):
        bounded_text(result[field], 1000)
    return result


def applicable_warnings(*, entries, decision_labels, proposal_context, dismissed=()):
    """Match structured labels, never repository names or arbitrary prose.

    Dismissal tokens bind relevant proposal context and complete epitaph content.
    """
    if type(decision_labels) is not list or len(decision_labels) > 32:
        raise ConfigurationError("Invalid decision labels.")
    if type(proposal_context) is not dict:
        raise ConfigurationError("Invalid proposal context.")
    if type(entries) not in (list, tuple) or len(entries) > 100:
        raise ConfigurationError("Invalid epitaph collection.")
    labels = sorted({_label(label) for label in decision_labels})
    context_digest = digest({"context": proposal_context, "labels": labels})
    matches = []
    seen = set()
    for raw in entries:
        entry = normalize_entry(raw)
        key = entry["key"]
        if key in seen:
            raise ConfigurationError("Duplicate epitaph identity.")
        seen.add(key)
        aliases = entry["aliases"]
        if not set(labels).intersection({key, *(_label(alias) for alias in aliases)}):
            continue
        token = digest({"context": context_digest, "entry": entry})
        if token not in dismissed:
            matches.append((entry["priority"], key, token, entry))
    matches.sort(key=lambda row: (-row[0], row[1]))
    return [
        {"entry": deepcopy(entry), "dismissal_token": token}
        for _, _, token, entry in matches[:MAX_WARNINGS]
    ]
