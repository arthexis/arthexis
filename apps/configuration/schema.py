"""Strict v1 configuration schema and typed record value validation."""

import re
from datetime import date, datetime

from .codec import ConfigurationError, canonical_json
from .rules import enforce_rules, validate_rules

IDENTIFIER = re.compile(r"^[a-z][a-z0-9_-]{0,79}$")
DECIMAL = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]*[1-9])?$")
TYPES = {"string", "integer", "boolean", "decimal", "date", "datetime", "relation"}


def identifier(value):
    if type(value) is not str or not IDENTIFIER.fullmatch(value):
        raise ConfigurationError("Invalid stable identifier.")
    return value


def _keys(value, required, optional=()):
    if type(value) is not dict or not set(required) <= value.keys() or (
        value.keys() - set(required) - set(optional)
    ):
        raise ConfigurationError("Missing or unknown configuration keys.")


def _label(value):
    if type(value) is not str or not value.strip() or len(value) > 200:
        raise ConfigurationError("Invalid display label.")


def scalar(kind, value):
    """Validate one scalar without coercing user data."""
    valid = False
    if kind == "string":
        valid = type(value) is str
    elif kind == "integer":
        valid = type(value) is int
    elif kind == "boolean":
        valid = type(value) is bool
    elif kind == "decimal":
        valid = (
            type(value) is str
            and len(value) <= 128
            and bool(DECIMAL.fullmatch(value))
            and value != "-0"
        )
    elif kind == "date":
        try:
            valid = type(value) is str and date.fromisoformat(value).isoformat() == value
        except ValueError:
            pass
    elif kind == "datetime":
        if type(value) is str and value.endswith("Z"):
            try:
                parsed = datetime.fromisoformat(value[:-1] + "+00:00")
                valid = parsed.isoformat().replace("+00:00", "Z") == value
            except ValueError:
                pass
    if not valid:
        raise ConfigurationError("Value does not match the configured field type.")
    canonical_json(value)
    return value


def validate_document(document):
    """Validate a v1 record definition and return a field-ID mapping."""
    canonical_json(document)
    _keys(document, ("schema_version", "kind", "fields"), ("label", "rules"))
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise ConfigurationError("Unsupported configuration schema version.")
    if document["kind"] not in ("record", "node_extension"):
        raise ConfigurationError("Unsupported record kind.")
    if "label" in document:
        _label(document["label"])
    fields = document["fields"]
    if type(fields) is not list or len(fields) > 128:
        raise ConfigurationError("Invalid field list.")
    result = {}
    for field in fields:
        _keys(field, ("id", "type"), ("label", "required", "default", "target", "visible"))
        key = identifier(field["id"])
        kind = field["type"]
        if key in result or type(kind) is not str or kind not in TYPES:
            raise ConfigurationError("Duplicate field or unsupported field type.")
        if "label" in field:
            _label(field["label"])
        if type(field.get("required", False)) is not bool:
            raise ConfigurationError("Required must be boolean.")
        if type(field.get("visible", True)) is not bool:
            raise ConfigurationError("Visible must be boolean.")
        if kind == "relation":
            if "target" not in field or "default" in field:
                raise ConfigurationError("Relations require a target and cannot default.")
            target = field["target"]
            _keys(target, ("definition", "revision"))
            identifier(target["definition"])
            if type(target["revision"]) is not int or target["revision"] < 1:
                raise ConfigurationError("Invalid target revision.")
        else:
            if "target" in field:
                raise ConfigurationError("Only relations may declare a target.")
            if "default" in field:
                scalar(kind, field["default"])
        result[key] = field
    validate_rules(document.get("rules", []), result, scalar, identifier)
    return result


def validate_compatible(previous, document):
    """Prevent incompatible v1 edits; existing records stay revision-pinned."""
    before = validate_document(previous)
    after = validate_document(document)
    if previous["kind"] != document["kind"] or not before.keys() <= after.keys():
        raise ConfigurationError("Record kind and published field IDs are stable.")
    for key, old in before.items():
        new = after[key]
        if old["type"] != new["type"]:
            raise ConfigurationError("Published field types are stable.")
        if old["type"] == "relation" and old["target"] != new["target"]:
            raise ConfigurationError("Published relation targets are stable in v1.")
    for key, new in after.items():
        if (
            new.get("required", False)
            and not before.get(key, {}).get("required", False)
            and "default" not in new
        ):
            raise ConfigurationError("New required fields need a scalar default.")


def validate_values(document, values, relations):
    """Validate complete scalar values and explicit relation IDs."""
    fields = validate_document(document)
    if type(values) is not dict or type(relations) is not dict:
        raise ConfigurationError("Values and relation IDs must be mappings.")
    canonical_json(values)
    canonical_json(relations)
    if (values.keys() | relations.keys()) - fields.keys():
        raise ConfigurationError("Unknown configured field.")
    normalized = {}
    for key, field in fields.items():
        kind = field["type"]
        if kind == "relation":
            if key in values:
                raise ConfigurationError("Relation IDs must use relational storage.")
            if key in relations:
                if type(relations[key]) is not int or relations[key] < 1:
                    raise ConfigurationError("Invalid relation record ID.")
            elif field.get("required", False):
                raise ConfigurationError("Missing required relation.")
        else:
            if key in relations:
                raise ConfigurationError("Scalar fields cannot contain relation links.")
            if key in values:
                normalized[key] = scalar(kind, values[key])
            elif "default" in field:
                normalized[key] = field["default"]
            elif field.get("required", False):
                raise ConfigurationError("Missing required scalar.")
    canonical_json(normalized)
    enforce_rules(document.get("rules", []), fields, normalized, relations)
    return normalized
