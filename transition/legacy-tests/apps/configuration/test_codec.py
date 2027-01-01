import pytest

from apps.configuration.codec import ConfigurationError, digest, dumps, loads
from apps.configuration.schema import validate_document, validate_values


def test_canonical_json_and_yaml_round_trip():
    first = loads('{"schema_version":1,"kind":"record","fields":[]}')
    second = loads(
        "kind: record\nfields: []\nschema_version: 1\n", format="yaml"
    )
    assert first == second
    assert digest(first) == digest(second)
    assert loads(dumps(first, format="yaml"), format="yaml") == first
    assert loads(dumps(first)) == first
    assert dumps(first) == '{"fields":[],"kind":"record","schema_version":1}'


@pytest.mark.parametrize(
    "text,format",
    [
        ('{"x":1,"x":2}', "json"),
        ('{"x":NaN}', "json"),
        ('{"x":1.5}', "json"),
        ('{"x":9007199254740992}', "json"),
        ('{"x":"\\ud800"}', "json"),
        ("x: 1\nx: 2", "yaml"),
        ("a: &x [1]\nb: *x", "yaml"),
        ("a: !!python/object:example {}", "yaml"),
        ("a: [1]\n---\nb: 2", "yaml"),
        ("[1: 2]", "yaml"),
        ("[" * 30 + "0" + "]" * 30, "json"),
        ("[" * 30 + "0" + "]" * 30, "yaml"),
        ('"' + "x" * (128 * 1024) + '"', "json"),
    ],
)
def test_reject_unsafe_or_nonportable_documents(text, format):
    with pytest.raises(ConfigurationError):
        loads(text, format=format)


def test_schema_and_typed_values():
    document = {
        "schema_version": 1,
        "kind": "record",
        "fields": [
            {"id": "count", "type": "integer", "required": True},
            {"id": "price", "type": "decimal", "default": "12.5"},
            {"id": "day", "type": "date"},
            {"id": "at", "type": "datetime"},
        ],
    }
    assert validate_document(document)["price"]["default"] == "12.5"
    assert validate_values(document, {"count": 2}, {}) == {"count": 2, "price": "12.5"}
    for values in (
        {"count": True},
        {"count": "2"},
        {},
        {"count": 1, "day": "2025-02-29"},
        {"count": 1, "at": "2025-01-01T00:00:00+00:00"},
        {"count": 1, "extra": 1},
    ):
        with pytest.raises(ConfigurationError):
            validate_values(document, values, {})
    for bad in (
        {**document, "schema_version": 2},
        {**document, "unknown": True},
        {**document, "fields": [document["fields"][0]] * 2},
        {**document, "fields": [{"id": "x", "type": "python"}]},
    ):
        with pytest.raises(ConfigurationError):
            validate_document(bad)


def test_yaml_round_trip_unicode_line_breaks_and_controls():
    value = {"text": "a\u0085b\u007fc\u009fd\u2028e\u2029f\ufeffg\ufffeh\U0001f389"}
    exported = dumps(value, format="yaml")
    assert loads(exported, format="yaml") == value
    assert digest(loads(exported, format="yaml")) == digest(value)
