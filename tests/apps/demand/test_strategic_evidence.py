from uuid import uuid4

import pytest

from apps.configuration import services as config
from apps.configuration.codec import ConfigurationError, digest
from apps.events.services import publish
from apps.workflows.models import SimulationReceipt
from apps.demand import strategic_links as links, strategy
from apps.workflows import services
from tests.apps.demand.test_strategy import _args
from tests.apps.demand.test_strategic_links import _entry, _hierarchy, _replace
from tests.apps.workflows.test_designer import _graph, _publish
from tests.apps.workflows.test_services import _args as transition_args, _start, setup

pytestmark = pytest.mark.django_db


def test_schema_pinned_metadata(setup):
    owner, _, _ = setup
    draft = config.create_definition(actor=owner, key="strategy-metadata", document={
        "schema_version": 1, "kind": "record", "fields": [
            {"id": "priority", "type": "integer", "required": True},
            {"id": "category", "type": "string", "default": "strategic"},
        ],
    })
    draft = config.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    schema = config.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    args = _args(owner, "root", "initiative", metadata_schema_id=schema.pk, metadata={"priority": 4})
    with pytest.raises(ConfigurationError):
        strategy.revise(**{**args, "metadata": {"priority": True}})
    with pytest.raises(ConfigurationError):
        strategy.revise(**{**args, "metadata_schema_id": None})
    result = strategy.revise(**args)
    assert result["metadata"] == {"priority": 4, "category": "strategic"}
    assert result["metadata_schema_id"] == schema.pk
    assert strategy.revise(**args) == result


def test_simulation_and_actual_workflow_have_distinct_evidence(setup):
    owner, subject, child = setup
    first, second = _hierarchy(owner)
    revision = _publish(owner, _graph(child))
    command = uuid4()
    result = {"status": "success", "effects": False, "graph_digest": revision.digest}
    simulation = SimulationReceipt.objects.create(
        revision=revision, subject=subject, subject_version=subject.version, command_id=command,
        request_digest=digest({}), result=result, result_digest=digest(result), actor=owner, owner_epoch=1,
        event=publish(event_type="workflow.simulated", producer="workflows",
                      payload={"revision_id": revision.pk, "command_id": str(command)}))
    _replace(owner, "first", [_entry("workflow_revision", revision.pk), _entry("simulation", simulation.pk)])
    args = dict(actor=owner, key="first", revision=1, link_revision=1, verifications=[
        {"criterion": 0, "kind": "simulation", "evidence_id": simulation.pk,
         "check": "simulation_success", "reason": "Design simulation only"},
    ])
    evidence = links.acceptance_preview(**args)
    assert evidence["evidence"]["criteria"][0]["scope"] == "simulation_only"
    accepted = links.accept(**args, expected_digest=evidence["evidence_digest"], command_id=uuid4())
    assert links.delivery(actor=owner, key="first", revision=1)["implementation"] == "unknown"
    assert not links.delivery(actor=owner, key="first", revision=1)["publication_verified"]
    started = _start(setup)
    services.transition(**transition_args(owner, started.instance_id, "approve"))
    terminal = services.transition(**transition_args(owner, started.instance_id, "continue"))
    _replace(owner, "second", [_entry("workflow", started.instance_id), _entry("transition", terminal.pk)])
    args = dict(actor=owner, key="second", revision=1, link_revision=1, verifications=[
        {"criterion": 0, "kind": "transition", "evidence_id": terminal.pk,
         "check": "workflow_success", "reason": "Actual local workflow completion"},
    ])
    evidence = links.acceptance_preview(**args)
    assert evidence["evidence"]["criteria"][0]["scope"] == "workflow_receipt"
    links.accept(**args, expected_digest=evidence["evidence_digest"], command_id=uuid4())
    assert links.delivery(actor=owner, key="second", revision=1)["acceptance_current"]
    config.update_record(actor=owner, record_id=subject.pk, expected_version=subject.version,
                         values={"ready": False}, relations={})
    assert not links.delivery(actor=owner, key="second", revision=1)["acceptance_current"]
    old = links.delivery(actor=owner, key="first", revision=1)
    assert old["acceptance"] == accepted and not old["acceptance_current"]
