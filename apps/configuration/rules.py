"""Closed, deterministic validation registry for revision-pinned records."""

import operator
from decimal import Decimal
from datetime import datetime

from .codec import ConfigurationError, canonical_json

COMPARISONS = {
    "eq": operator.eq,
    "ne": operator.ne,
    "lt": operator.lt,
    "le": operator.le,
    "gt": operator.gt,
    "ge": operator.ge,
}
ORDERED = {"integer", "decimal", "date", "datetime", "string"}
OPERATORS = frozenset(COMPARISONS) | {"one_of", "length_max", "required_if"}


class RuleViolation(ConfigurationError):
    """A declared validation failed; expose only stable rule and field IDs."""

    def __init__(self, rule_id, field_id):
        self.rule_id = rule_id
        self.field_id = field_id
        super().__init__(f"Validation {rule_id} failed for field {field_id}.")


def validate_rules(rules, fields, scalar, identifier):
    """Check rule shape, dependencies, operand types and literal bounds."""
    if type(rules) is not list or len(rules) > 128:
        raise ConfigurationError("Invalid validation list.")
    seen = set()
    for rule in rules:
        if type(rule) is not dict or not {"id", "field", "op"} <= rule.keys():
            raise ConfigurationError("Invalid validation rule.")
        rule_id = identifier(rule["id"])
        field = identifier(rule["field"])
        op = rule["op"]
        if rule_id in seen or field not in fields or type(op) is not str or op not in OPERATORS:
            raise ConfigurationError("Unknown field/operator or duplicate validation ID.")
        seen.add(rule_id)
        kind = fields[field]["type"]
        extra = rule.keys() - {"id", "field", "op"}
        if op == "required_if":
            if extra != {"other", "value"}:
                raise ConfigurationError("Conditional requirement needs other and value.")
            other = identifier(rule["other"])
            if other == field or other not in fields or fields[other]["type"] == "relation":
                raise ConfigurationError("Invalid conditional dependency.")
            scalar(fields[other]["type"], rule["value"])
            continue
        if kind == "relation":
            raise ConfigurationError("Scalar validation cannot compare relation IDs.")
        if op == "one_of":
            if extra != {"value"} or type(rule["value"]) is not list or not 1 <= len(rule["value"]) <= 128:
                raise ConfigurationError("Choice validation needs a bounded nonempty list.")
            choices = [canonical_json(scalar(kind, value)) for value in rule["value"]]
            if len(set(choices)) != len(choices):
                raise ConfigurationError("Duplicate validation choice.")
        elif op == "length_max":
            if extra != {"value"} or kind != "string" or type(rule["value"]) is not int or not 0 <= rule["value"] <= 131072:
                raise ConfigurationError("Invalid string length validation.")
        else:
            if op not in ("eq", "ne") and kind not in ORDERED:
                raise ConfigurationError("Field type does not support ordering.")
            if extra == {"value"}:
                scalar(kind, rule["value"])
            elif extra == {"other"}:
                other = identifier(rule["other"])
                if other == field or other not in fields or fields[other]["type"] != kind:
                    raise ConfigurationError("Comparison requires distinct same-type fields.")
            else:
                raise ConfigurationError("Comparison requires exactly one operand.")


def _comparable(kind, value):
    if kind == "decimal":
        return Decimal(value)
    if kind == "datetime":
        return datetime.fromisoformat(value[:-1] + "+00:00")
    return value


def enforce_rules(rules, fields, values, relations):
    """Evaluate validated rules on normalized values, before any record write."""
    for rule in rules:
        field, op = rule["field"], rule["op"]
        if op == "required_if":
            other = rule["other"]
            if other in values and values[other] == rule["value"]:
                if field not in values and field not in relations:
                    raise RuleViolation(rule["id"], field)
            continue
        # Optional absent fields are not values. Requiredness is separate.
        if field not in values:
            continue
        left = values[field]
        if op == "one_of":
            valid = left in rule["value"]
        elif op == "length_max":
            valid = len(left) <= rule["value"]
        else:
            if "other" in rule:
                if rule["other"] not in values:
                    continue
                right = values[rule["other"]]
            else:
                right = rule["value"]
            kind = fields[field]["type"]
            valid = COMPARISONS[op](_comparable(kind, left), _comparable(kind, right))
        if not valid:
            raise RuleViolation(rule["id"], field)
