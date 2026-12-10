"""Strict fixture event and issue schemas. External text is inert data."""

import hashlib
import hmac
import re
from datetime import datetime
from uuid import UUID

from apps.configuration.codec import ConfigurationError, canonical_json, loads

NAME = re.compile(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}")


def positive(value):
    if type(value) is not int or not 1 <= value <= 2**53 - 1:
        raise ConfigurationError("Expected positive portable identifier.")
    return value


def repository_name(value):
    if type(value) is not str or NAME.fullmatch(value) is None or len(value) > 200:
        raise ConfigurationError("Invalid repository display name.")
    return value


def issue_payload(value):
    canonical_json(value)
    if type(value) is not dict or value.keys() != {
        "id", "repository_id", "number", "title", "state", "updated_at",
    }:
        raise ConfigurationError("Invalid fixture issue shape.")
    for key in ("id", "repository_id", "number"):
        positive(value[key])
    if (
        type(value["title"]) is not str or not 1 <= len(value["title"]) <= 256
        or any(ord(char) < 32 for char in value["title"])
        or value["state"] not in ("open", "closed")
    ):
        raise ConfigurationError("Invalid issue metadata.")
    stamp = value["updated_at"]
    try:
        if type(stamp) is not str or not stamp.endswith("Z"):
            raise ValueError
        parsed = datetime.fromisoformat(stamp[:-1] + "+00:00")
        if parsed.isoformat().replace("+00:00", "Z") != stamp:
            raise ValueError
    except ValueError as exc:
        raise ConfigurationError("Expected canonical UTC issue timestamp.") from exc
    return parsed


def verify_delivery(*, body, signature, fixture_key):
    """Fixture signature contract; not a production GitHub webhook endpoint.

    The trusted test adapter supplies the key, not an untrusted request field.
    The signed envelope includes its delivery identity and repository ID.
    """
    if (
        type(body) is not bytes or len(body) > 128 * 1024
        or type(fixture_key) is not bytes or len(fixture_key) < 32
        or type(signature) is not str or len(signature) != 71
        or re.fullmatch(r"sha256=[0-9a-f]{64}", signature) is None
    ):
        raise ConfigurationError("Invalid fixture signature input.")
    expected = "sha256=" + hmac.new(fixture_key, body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise ConfigurationError("Fixture signature verification failed.")
    try:
        envelope = loads(body.decode("utf-8"))
    except UnicodeError as exc:
        raise ConfigurationError("Invalid fixture delivery encoding.") from exc
    if type(envelope) is not dict or envelope.keys() != {"delivery_id", "issue"}:
        raise ConfigurationError("Invalid fixture delivery envelope.")
    try:
        delivery_id = UUID(envelope["delivery_id"])
        if str(delivery_id) != envelope["delivery_id"]:
            raise ValueError
    except (ValueError, TypeError, AttributeError) as exc:
        raise ConfigurationError("Invalid fixture delivery identity.") from exc
    issue_payload(envelope["issue"])
    return delivery_id, hashlib.sha256(body).hexdigest(), envelope["issue"]
