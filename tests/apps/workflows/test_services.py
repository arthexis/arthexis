from copy import deepcopy
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied

from apps.configuration import services as config
from apps.configuration.codec import ConfigurationError
from apps.events.models import EventEnvelope
from apps.governance.models import GovernanceEvent
from apps.governance.services import bootstrap_owner, recover_owner_locally
from apps.workflows import definitions, services
from apps.workflows.definitions import WorkflowConflict
from apps.workflows.models import Transition, WorkflowInstance
from tests.apps.workflows.test_graph import GRAPH, SUBJECT

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup(django_user_model):
    owner = django_user_model.objects.create_superuser(username="workflow-owner")
    bootstrap_owner(actor=owner)
    draft = config.create_definition(actor=owner, key="work", document=SUBJECT)
    draft = config.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    schema = config.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    subject = config.create_record(actor=owner, revision_id=schema.pk, values={"ready": True}, relations={})
    draft = definitions.create_definition(actor=owner, key="review", graph=GRAPH)
    draft = definitions.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    revision = definitions.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    return owner, subject, revision


def _start(setup, command_id=None):
    owner, subject, revision = setup
    return services.start(actor=owner, revision_id=revision.pk, subject_id=subject.pk,
                          expected_subject_version=subject.version, command_id=command_id or uuid4())


def _args(owner, instance_id, outcome):
    preview = services.preview_transition(actor=owner, instance_id=instance_id, outcome=outcome)
    return dict(actor=owner, instance_id=instance_id, outcome=outcome,
                expected_version=preview["version"], expected_subject_version=preview["subject_version"],
                approval_digest=preview["approval_digest"], command_id=uuid4())


def test_persistent_wait_terminal_and_idempotent_receipts(setup):
    owner, _, _ = setup
    key = uuid4()
    start = _start(setup, key)
    assert _start(setup, key).pk == start.pk
    args = _args(owner, start.instance_id, "approve")
    approval = services.transition(**args)
    assert approval.target_step == "wait"
    assert services.transition(**args).pk == approval.pk
    with pytest.raises(WorkflowConflict):
        services.transition(**{**args, "outcome": "reject"})
    done = services.transition(**_args(owner, start.instance_id, "continue"))
    assert done.status == "success"
    assert services.transition(**args).pk == approval.pk
    with pytest.raises(WorkflowConflict):
        services.preview_transition(actor=owner, instance_id=start.instance_id, outcome="continue")
    state = services.inspect(actor=owner, instance_id=start.instance_id)
    assert state["step"] == "done" and state["version"] == 3
    assert [entry["sequence"] for entry in state["history"]] == [1, 2, 3]
    assert EventEnvelope.objects.filter(producer="workflows").count() == 3
    with pytest.raises(ConfigurationError):
        Transition.objects.filter(pk=approval.pk).update(outcome="reject")


def test_subject_change_and_stale_approval(setup):
    owner, subject, _ = setup
    started = _start(setup)
    args = _args(owner, started.instance_id, "approve")
    config.update_record(actor=owner, record_id=subject.pk, expected_version=subject.version,
                         values={"ready": False}, relations={})
    with pytest.raises(WorkflowConflict):
        services.transition(**args)
    with pytest.raises(ConfigurationError):
        services.preview_transition(actor=owner, instance_id=started.instance_id, outcome="approve")
    assert Transition.objects.count() == 1


def test_owner_recovery_invalidates_preview_and_draft_review(setup, django_user_model):
    owner, _, revision = setup
    started = _start(setup)
    args = _args(owner, started.instance_id, "approve")
    definition = revision.definition
    draft = definitions.save_draft(actor=owner, definition_id=definition.pk,
                                   expected_version=definition.version, graph=GRAPH)
    reviewed = definitions.review_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    second = django_user_model.objects.create_superuser(username="new-owner")
    recover_owner_locally(owner_id=second.pk, expected_epoch=1)
    with pytest.raises(PermissionDenied):
        services.transition(**args)
    with pytest.raises(WorkflowConflict):
        services.transition(**{**args, "actor": second})
    with pytest.raises(WorkflowConflict):
        definitions.publish_draft(actor=second, definition_id=reviewed.pk, expected_version=reviewed.version)
    assert services.transition(**_args(second, started.instance_id, "approve")).owner_epoch == 2


def test_revision_pinning_and_outbox_rollback(setup, monkeypatch):
    owner, _, revision = setup
    started = _start(setup)
    definition = revision.definition
    graph = deepcopy(GRAPH)
    graph["steps"]["review"]["edges"]["approve"].pop("guard")
    draft = definitions.save_draft(actor=owner, definition_id=definition.pk,
                                   expected_version=definition.version, graph=graph)
    draft = definitions.review_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    new = definitions.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    assert new.number == 2
    assert WorkflowInstance.objects.get(pk=started.instance_id).revision_id == revision.pk
    args = _args(owner, started.instance_id, "approve")

    def fail(**kwargs):
        raise RuntimeError("outbox unavailable")

    monkeypatch.setattr(services, "publish", fail)
    with pytest.raises(RuntimeError):
        services.transition(**args)
    assert WorkflowInstance.objects.get(pk=started.instance_id).version == 1
    assert Transition.objects.count() == 1
    assert EventEnvelope.objects.filter(producer="workflows").count() == 1
    assert not GovernanceEvent.objects.filter(operation="workflow.transition").exists()
