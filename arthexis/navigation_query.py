"""Only for read-only human-facing navigation, never action/API payloads."""
from apps.configuration.codec import ConfigurationError

# Common external link attribution is not application input. Ignore exact
# names, never an arbitrary prefix or an authority/redirect parameter.
ATTRIBUTION = frozenset({
    "utm_source", "utm_medium", "utm_campaign", "utm_term",
    "utm_content", "utm_id", "utm_source_platform", "utm_creative_format",
    "utm_marketing_tactic", "gclid", "fbclid", "msclkid",
})


def navigation_query(query, fields):
    """Return functional singleton fields without forwarding attribution."""
    if set(query) - set(fields) - ATTRIBUTION:
        raise ConfigurationError("Unexpected navigation parameter.")
    if any(len(query.getlist(key)) != 1 for key in set(query) & set(fields)):
        raise ConfigurationError("Repeated navigation parameter.")
    return {key: query[key] for key in fields if key in query}
