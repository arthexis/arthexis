import pytest

from apps.configuration.codec import ConfigurationError, digest, dumps, loads
from apps.configuration.rules import RuleViolation
from apps.configuration.schema import validate_document, validate_values


def definition(*rules):
    return {
        "schema_version": 1,
        "kind": "record",
        "fields": [
            {"id": "minimum", "type": "integer", "default": 1},
            {"id": "maximum", "type": "integer"},
            {"id": "price", "type": "decimal"},
            {"id": "ready", "type": "boolean"},
            {"id": "note", "type": "string", "visible": False},
        ],
        "rules": list(rules),
    }


def test_typed_rules_use_defaults_and_cross_field_dependencies():
    doc = definition(
        {"id": "range", "field": "maximum", "op": "ge", "other": "minimum"},
        {"id": "cost", "field": "price", "op": "lt", "value": "10"},
        {"id": "note-needed", "field": "note", "op": "required_if", "other": "ready", "value": True},
        {"id": "length", "field": "note", "op": "length_max", "value": 20},
    )
    values = {"maximum": 3, "price": "9.5", "ready": True, "note": "approved"}
    assert validate_values(doc, values, {}) == {**values, "minimum": 1}
    assert digest(loads(dumps(doc, format="yaml"), format="yaml")) == digest(doc)
    for changed, rule in (
        ({"maximum": 0}, "range"),
        ({"price": "11"}, "cost"),
        ({"note": "x" * 21}, "length"),
    ):
        with pytest.raises(RuleViolation) as exc:
            validate_values(doc, {**values, **changed}, {})
        assert exc.value.rule_id == rule
    with pytest.raises(RuleViolation):
        validate_values(doc, {"ready": True}, {})
    assert validate_values(doc, {}, {}) == {"minimum": 1}


@pytest.mark.parametrize("rule", [
    {"id": "x", "field": "missing", "op": "eq", "value": 1},
    {"id": "x", "field": "minimum", "op": "eval", "value": "1"},
    {"id": "x", "field": "minimum", "op": "eq", "value": True},
    {"id": "x", "field": "minimum", "op": "ge", "other": "note"},
    {"id": "x", "field": "minimum", "op": "ge", "other": "minimum"},
    {"id": "x", "field": "ready", "op": "lt", "value": True},
    {"id": "x", "field": "minimum", "op": "one_of", "value": [1, 1]},
    {"id": "x", "field": "note", "op": "length_max", "value": -1},
    {"id": "x", "field": "note", "op": "required_if", "other": "note", "value": "x"},
    {"id": "x", "field": "minimum", "op": "eq", "value": 1, "other": "maximum"},
])
def test_reject_invalid_validation_dependencies(rule):
    with pytest.raises(ConfigurationError):
        validate_document(definition(rule))


def test_legacy_definition_and_choices():
    doc = definition({"id": "choice", "field": "minimum", "op": "one_of", "value": [1, 3]})
    assert validate_values(doc, {}, {}) == {"minimum": 1}
    with pytest.raises(RuleViolation):
        validate_values(doc, {"minimum": 2}, {})
    doc.pop("rules")
    assert validate_values(doc, {"minimum": 2}, {}) == {"minimum": 2}
