"""Disposable self-hosted product pilot using ordinary domain services."""
import json
from pathlib import Path
from uuid import UUID

import pytest

from apps.demand import drives
from apps.workflows import definitions, services
from apps.workflows.models import WorkflowInstance
from tests.apps.demand.test_drives import checkpoint, context, prepare_args
from tests.apps.workflows.test_services import _args, setup

pytestmark = pytest.mark.django_db


def test_arthexis_software_workflow_pilot(setup):
    owner, subject, _ = setup
    graph = json.loads((Path(__file__).resolve().parents[3] /
                        "docs/examples/software-development-workflow.json").read_text())
    draft = definitions.create_definition(actor=owner, key="software-development", graph=graph)
    draft = definitions.review_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    revision = definitions.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    ctx, started = context((owner, subject, revision), "arthexis")
    first = drives.prepare(**prepare_args(ctx))
    assert first["handoff"]["workflow_step"] == "design"
    data = checkpoint(ctx, first, started.pk)
    data["report"]["next_action"] = "advance"
    receipt = drives.record_checkpoint(**data)
    assert receipt["acceptance"] == "not_evaluated"
    assert WorkflowInstance.objects.get(pk=started.instance_id).step == "design"
    # A separate owner-governed workflow transition, not a Drive side effect.
    services.transition(**_args(owner, started.instance_id, "reviewed"))
    next_turn = drives.prepare(**prepare_args(ctx))
    assert next_turn["drive_id"] == first["drive_id"]
    assert next_turn["handoff"]["workflow_step"] == "implementation"
    assert next_turn["sequence"] == 2
    recovered = drives.context(actor=owner, drive_id=UUID(next_turn["drive_id"]),
                               attempt_id=UUID(next_turn["handoff"]["attempt_id"]),
                               handoff_digest=next_turn["handoff_digest"])
    assert recovered["previous_checkpoint"] == receipt
    assert not recovered["execution_authorized"]
