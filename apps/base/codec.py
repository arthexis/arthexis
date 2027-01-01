"""Bounded canonical JSON v1 and safe YAML interchange (no execution)."""

import hashlib
import json
import re

import yaml

MAX_BYTES = 128 * 1024
MAX_DEPTH = 24
MAX_NODES = 4096
MAX_INTEGER = 2**53 - 1


class ConfigurationError(ValueError):
    """Invalid or unsupported configuration input."""


def _mapping(pairs):
    result = {}
    for key, value in pairs:
        if type(key) is not str or key in result:
            raise ConfigurationError("Mapping keys must be unique strings.")
        result[key] = value
    return result


def _reject_number(value):
    raise ConfigurationError("Use integers or exact decimal strings, not floats.")


class _Loader(yaml.SafeLoader):
    # Do not inherit YAML 1.1 implicit booleans, timestamps, or number formats.
    yaml_implicit_resolvers = {}


_Loader.add_implicit_resolver(
    "tag:yaml.org,2002:bool", re.compile(r"^(?:true|false)$"), list("tf")
)
_Loader.add_implicit_resolver(
    "tag:yaml.org,2002:null", re.compile(r"^(?:null)$"), ["n"]
)
_Loader.add_implicit_resolver(
    "tag:yaml.org,2002:int", re.compile(r"^-?(?:0|[1-9][0-9]*)$"), list("-0123456789")
)


def _yaml_mapping(loader, node):
    return _mapping(
        (loader.construct_object(key), loader.construct_object(value))
        for key, value in node.value
    )


_Loader.add_constructor("tag:yaml.org,2002:map", _yaml_mapping)


def _check_size(text):
    if not isinstance(text, str):
        raise ConfigurationError("Configuration must be text.")
    try:
        size = len(text.encode("utf-8"))
    except UnicodeError as exc:
        raise ConfigurationError("Invalid Unicode in configuration.") from exc
    if size > MAX_BYTES:
        raise ConfigurationError("Configuration exceeds the byte limit.")


def _check_tree(value, *, max_nodes=MAX_NODES):
    nodes = 0

    def visit(item, depth):
        nonlocal nodes
        nodes += 1
        if nodes > max_nodes or depth > MAX_DEPTH:
            raise ConfigurationError("Configuration exceeds structural limits.")
        if type(item) is dict:
            for key, child in item.items():
                if type(key) is not str:
                    raise ConfigurationError("Mapping keys must be strings.")
                visit(key, depth + 1)
                visit(child, depth + 1)
        elif type(item) is list:
            for child in item:
                visit(child, depth + 1)
        elif type(item) is int:
            if abs(item) > MAX_INTEGER:
                raise ConfigurationError("Integer exceeds the portable range.")
        elif item is not None and type(item) not in (str, bool):
            raise ConfigurationError("Unsupported configuration value.")

    visit(value, 0)


def canonical_json(value, *, max_nodes=MAX_NODES):
    """Return the v1 canonical UTF-8 representation as text."""
    _check_tree(value, max_nodes=max_nodes)
    result = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    _check_size(result)
    return result


def digest(value):
    """SHA-256 of canonical v1 JSON bytes."""
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def loads(text, *, format="json"):
    """Read bounded JSON or a YAML subset with JSON-compatible scalar semantics."""
    _check_size(text)
    try:
        if format == "json":
            value = json.loads(
                text,
                object_pairs_hook=_mapping,
                parse_float=_reject_number,
                parse_constant=_reject_number,
            )
        elif format == "yaml":
            depth = count = 0
            for event in yaml.parse(text, Loader=_Loader):
                count += 1
                if (
                    isinstance(event, yaml.AliasEvent)
                    or getattr(event, "anchor", None) is not None
                    or getattr(event, "tag", None) is not None
                ):
                    raise ConfigurationError("YAML aliases, anchors and tags are forbidden.")
                if isinstance(event, (yaml.MappingStartEvent, yaml.SequenceStartEvent)):
                    depth += 1
                elif isinstance(event, (yaml.MappingEndEvent, yaml.SequenceEndEvent)):
                    depth -= 1
                if depth > MAX_DEPTH or count > MAX_NODES * 2:
                    raise ConfigurationError("YAML exceeds structural limits.")
            value = yaml.load(text, Loader=_Loader)
        else:
            raise ConfigurationError("Unsupported configuration format.")
    except (yaml.YAMLError, RecursionError, ValueError) as exc:
        if isinstance(exc, ConfigurationError):
            raise
        raise ConfigurationError("Invalid configuration document.") from exc
    canonical_json(value)
    return value


def dumps(value, *, format="json"):
    """Export a canonical document; YAML uses explicit quoted string scalars."""
    text = canonical_json(value)
    if format == "json":
        return text
    if format == "yaml":
        # Escape YAML-specific line breaks and forbidden literal control ranges.
        # Keep astral Unicode intact: YAML does not combine JSON surrogate pairs.
        return re.sub(
            r"[\x7f-\x9f\u2028\u2029\ufeff\ufffe\uffff]",
            lambda match: f"\\u{ord(match.group()):04x}",
            text,
        )
    raise ConfigurationError("Unsupported configuration format.")
