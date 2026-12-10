"""Bounded, configuration-only snapshots; no credentials or runtime ledgers."""

from types import SimpleNamespace

from apps.configuration.codec import ConfigurationError, canonical_json, digest, loads
from apps.configuration.models import Revision
from apps.configuration.schema import identifier, validate_compatible, validate_document
from apps.integrations.skills import get_skill, skill_catalog
from apps.workflows import advanced, definitions
from apps.workflows.action_registry import catalog
from apps.workflows.models import WorkflowRevision

MAX_ARTIFACTS = 128


def _shape(value, keys):
    if type(value) is not dict or value.keys() != set(keys.split()):
        raise ConfigurationError("Invalid recovery object.")


def action_manifest():
    return [{"name": item.name, "version": item.version, "provider": item.provider,
             "effect": item.effect, "parameters": [list(pair) for pair in item.parameters]}
            for item in catalog()]


def _row(row, kind):
    document = row.document if kind == "configuration" else row.graph
    return {"id": row.pk, "key": row.definition.key, "number": row.number,
            "document": canonical_json(document), "digest": row.digest}


def verify_snapshot(snapshot, *, installed=True):
    canonical_json(snapshot)
    _shape(snapshot, "schema_version configuration workflows skills actions")
    if type(snapshot["schema_version"]) is not int or snapshot["schema_version"] != 1:
        raise ConfigurationError("Unsupported recovery schema.")
    total = 0
    schemas, children = {}, {}
    for kind, model in (("configuration", Revision), ("workflows", WorkflowRevision)):
        rows = snapshot[kind]
        if type(rows) is not list:
            raise ConfigurationError("Invalid recovery artifact list.")
        total += len(rows)
        if total > MAX_ARTIFACTS:
            raise ConfigurationError("Recovery artifact budget exceeded.")
        seen, latest, last_id = set(), {}, 0
        for item in rows:
            _shape(item, "id key number document digest")
            pk = definitions.positive(item["id"])
            number = definitions.positive(item["number"])
            key = identifier(item["key"])
            if pk <= last_id or (key, number) in seen or number != latest.get(key, 0) + 1:
                raise ConfigurationError("Invalid revision order or missing history.")
            last_id = pk
            latest[key] = number
            seen.add((key, number))
            doc = loads(item["document"])
            if canonical_json(doc) != item["document"] or digest(doc) != item["digest"]:
                raise ConfigurationError("Artifact digest mismatch.")
            if installed:
                row = model.objects.select_related("definition").filter(pk=pk).first()
                if row is None or _row(row, kind) != item:
                    raise ConfigurationError("Installed revision differs from accepted artifact.")
                if kind == "configuration":
                    from apps.configuration.services import _dependencies

                    expected = {name: target.pk for name, target in _dependencies(doc).items()}
                    if expected != dict(row.dependencies.values_list("field_id", "target_id")):
                        raise ConfigurationError("Configuration dependency evidence mismatch.")
                    if number > 1:
                        prior = Revision.objects.get(definition=row.definition, number=number - 1)
                        validate_compatible(prior.document, doc)
                else:
                    subject = definitions._subject(doc)
                    if subject.pk != row.subject_revision_id:
                        raise ConfigurationError("Workflow subject pin mismatch.")
                    pins = advanced.validate(doc, subject) if doc["schema_version"] == 2 else {}
                    if set(row.child_pins.values_list("child_id", flat=True)) != set(pins):
                        raise ConfigurationError("Workflow dependency evidence mismatch.")
            if kind == "configuration":
                fields = validate_document(doc)
                for field in fields.values():
                    if field["type"] == "relation" and (field["target"]["definition"], field["target"]["revision"]) not in schemas:
                        raise ConfigurationError("Missing or forward configuration dependency.")
                if number > 1:
                    validate_compatible(schemas[(key, number - 1)].document, doc)
                schemas[(key, number)] = SimpleNamespace(pk=pk, definition=SimpleNamespace(key=key),
                                                         number=number, document=doc)
            else:
                from apps.workflows.graph import subject_reference, validate_graph

                ref = subject_reference(doc)
                subject = schemas.get((ref["definition"], ref["revision"]))
                if subject is None:
                    raise ConfigurationError("Missing workflow subject dependency.")
                if doc["schema_version"] == 2:
                    advanced.validate(doc, subject, lookup=children.get)
                else:
                    validate_graph(doc, subject.document)
                children[pk] = SimpleNamespace(pk=pk, subject_revision_id=subject.pk,
                                               graph=doc, digest=item["digest"])
    if type(snapshot["skills"]) is not list or len(snapshot["skills"]) > 64:
        raise ConfigurationError("Invalid skill pins.")
    pins = []
    for item in snapshot["skills"]:
        _shape(item, "id version digest")
        skill = get_skill(item["id"], item["version"])
        if skill["digest"] != item["digest"]:
            raise ConfigurationError("Skill pin unavailable.")
        pins.append((item["id"], item["version"]))
    if pins != sorted(set(pins)):
        raise ConfigurationError("Duplicate or unordered skill pins.")
    if snapshot["actions"] != action_manifest():
        raise ConfigurationError("Installed action contracts differ.")
    if installed:
        config_ids = {item["id"] for item in snapshot["configuration"]}
        workflow_ids = {item["id"] for item in snapshot["workflows"]}
        for row in Revision.objects.filter(pk__in=config_ids):
            if set(row.dependencies.values_list("target_id", flat=True)) - config_ids:
                raise ConfigurationError("Configuration dependency outside bundle.")
        for row in WorkflowRevision.objects.filter(pk__in=workflow_ids):
            if row.subject_revision_id not in config_ids or set(row.child_pins.values_list("child_id", flat=True)) - workflow_ids:
                raise ConfigurationError("Workflow dependency outside bundle.")
    return snapshot


def capture():
    """Only published revisions, not mutable drafts, records, accounts or logs."""
    snapshot = {"schema_version": 1,
                "configuration": [_row(row, "configuration") for row in Revision.objects.select_related("definition").order_by("pk")[:MAX_ARTIFACTS + 1]],
                "workflows": [_row(row, "workflows") for row in WorkflowRevision.objects.select_related("definition").order_by("pk")[:MAX_ARTIFACTS + 1]],
                "skills": [{key: skill[key] for key in ("id", "version", "digest")} for skill in skill_catalog()],
                "actions": action_manifest()}
    return verify_snapshot(snapshot)


def envelope(snapshot, origin):
    body = {"schema_version": 1, "snapshot": snapshot, "source": origin}
    result = {**body, "digest": digest(body)}
    canonical_json(result)
    return result


def verify_envelope(document, expected_digest):
    value = loads(document)
    _shape(value, "schema_version snapshot source digest")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise ConfigurationError("Unsupported backup version.")
    _shape(value["source"], "namespace release release_digest")
    from uuid import UUID

    try:
        if str(UUID(value["source"]["namespace"])) != value["source"]["namespace"]:
            raise ValueError
    except (TypeError, ValueError, AttributeError) as exc:
        raise ConfigurationError("Invalid source namespace.") from exc
    definitions.positive(value["source"]["release"])
    body = {key: value[key] for key in ("schema_version", "snapshot", "source")}
    if (value["digest"] != expected_digest or digest(body) != expected_digest
            or digest(value["snapshot"]) != value["source"]["release_digest"]):
        raise ConfigurationError("Backup checksum mismatch.")
    verify_snapshot(value["snapshot"], installed=False)
    return value
