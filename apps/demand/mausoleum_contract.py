"""Pure advisory matching; callers supply only authorized entries and context.

No persistence, authorization decisions, external calls or dispatch.
"""
from copy import deepcopy
from apps.configuration.codec import ConfigurationError, digest

MAX_WARNINGS = 2


def _label(value):
    if type(value) is not str or not value.strip() or len(value) > 160:
        raise ConfigurationError("Invalid decision label.")
    return " ".join(value.casefold().split())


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
    for entry in entries:
        if type(entry) is not dict or set(entry) != {
            "key", "aliases", "priority", "epitaph", "why", "reconsider", "evidence"
        }:
            raise ConfigurationError("Invalid epitaph fields.")
        key = _label(entry["key"])
        if key in seen or type(entry["priority"]) is not int:
            raise ConfigurationError("Invalid epitaph identity or priority.")
        seen.add(key)
        aliases = entry["aliases"]
        if type(aliases) is not list or len(aliases) > 16:
            raise ConfigurationError("Invalid epitaph aliases.")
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
