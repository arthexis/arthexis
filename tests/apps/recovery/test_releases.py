"""Recovery domain: exact review, immutable history and no external dependencies."""

from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.configuration import services as config
from apps.configuration.codec import ConfigurationError, canonical_json
from apps.governance.services import bootstrap_owner, recover_owner_locally
from apps.recovery import bundle, services
from apps.recovery.models import Publication, RecoveryState, Release
from apps.workflows import definitions, executions
from apps.workflows import services as workflows
from apps.workflows.models import WorkflowDefinition

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def owner(django_user_model):
    row = django_user_model.objects.create_superuser(username="recovery-owner")
    bootstrap_owner(actor=row)
    return row


def _seed(owner):
    return services.bootstrap_locally(owner_id=owner.pk)


def _new_artifacts(owner):
    draft = config.create_definition(actor=owner, key="recovery-test",
        document={"schema_version": 1, "kind": "record", "fields": [
            {"id": "private", "type": "string"},
        ]})
    draft = config.review_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    schema = config.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    graph = {"schema_version": 1, "subject": {"definition": "recovery-test", "revision": 1},
             "start": "wait", "steps": {
                 "wait": {"kind": "wait", "edges": {"continue": {"target": "done"}}},
                 "done": {"kind": "terminal", "result": "success"},
             }}
    draft = definitions.create_definition(actor=owner, key="recovery-workflow", graph=graph)
    draft = definitions.review_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    revision = definitions.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    return schema, revision


def _proposal(owner):
    view = services.preview(actor=owner)
    args = {"actor": owner, "expected_version": view["version"], "expected_digest": view["digest"],
            "command_id": uuid4()}
    proposal = services.propose(**args)
    assert services.propose(**args).pk == proposal.pk
    return proposal, view


def _approve(owner, proposal, outcome="approve"):
    view = workflows.preview_transition(actor=owner, instance_id=proposal.instance_id, outcome=outcome)
    workflows.transition(actor=owner, instance_id=proposal.instance_id, outcome=outcome,
                         expected_version=view["version"], expected_subject_version=view["subject_version"],
                         approval_digest=view["approval_digest"], command_id=uuid4())


def _accept(owner, proposal, view):
    return services.accept(actor=owner, publication_id=proposal.pk,
                           expected_version=view["version"], expected_digest=view["digest"])


def test_bootstrap_review_publication_rollback_and_invalid_drafts(owner, monkeypatch):
    # Fail if recovery tries to open an external connection.
    import socket

    def unavailable(*args, **kwargs):
        raise OSError("GitHub, broker and AI unavailable")

    monkeypatch.setattr(socket, "create_connection", unavailable)
    first = _seed(owner)
    assert not services.diagnostics_locally()["dispatch"]
    _, revision = _new_artifacts(owner)
    proposal, view = _proposal(owner)
    with pytest.raises(ConfigurationError):
        _accept(owner, proposal, view)
    _approve(owner, proposal)
    second = _accept(owner, proposal, view)
    assert second.sequence == 2 and second.previous_id == first.pk
    assert second.digest == view["digest"]
    assert RecoveryState.objects.get().mode == "paused"
    # Unsupported corruption of an unpublished draft must not poison accepted history.
    WorkflowDefinition.objects.filter(pk=revision.definition_id).update(draft={"broken": True})
    status = services.diagnostics_locally()
    assert status["release_valid"] and not status["draft_valid"]
    archive = services.export(actor=owner)
    assert bundle.verify_envelope(canonical_json(archive), archive["digest"]) == archive
    state = RecoveryState.objects.get()
    third = services.rollback_locally(owner_id=owner.pk, expected_version=state.version,
                                      release_id=first.pk, expected_digest=first.digest)
    assert third.sequence == 3 and third.digest == first.digest
    assert Release.objects.count() == 3
    assert WorkflowDefinition.objects.get(pk=revision.definition_id).latest_revision == 1
    with pytest.raises(ConfigurationError):
        Release.objects.filter(pk=second.pk).update(digest="0" * 64)


def test_stale_proposal_rejection_and_transactional_acceptance(owner, monkeypatch):
    _seed(owner)
    proposal, view = _proposal(owner)
    _approve(owner, proposal, "reject")
    with pytest.raises(ConfigurationError):
        _accept(owner, proposal, view)
    proposal, view = _proposal(owner)
    _approve(owner, proposal)
    _new_artifacts(owner)
    with pytest.raises(ConfigurationError):
        _accept(owner, proposal, view)
    proposal, view = _proposal(owner)
    _approve(owner, proposal)

    def fail(**kwargs):
        raise RuntimeError("audit failure")

    with monkeypatch.context() as patch:
        patch.setattr(services, "publish", fail)
        with pytest.raises(RuntimeError):
            _accept(owner, proposal, view)
    assert RecoveryState.objects.get().active.sequence == 1
    assert Release.objects.count() == 1
    assert _accept(owner, proposal, view).sequence == 2


def test_dispatch_paused_and_resume_requires_resolved_evidence(owner):
    _seed(owner)
    schema, revision = _new_artifacts(owner)
    proposal, view = _proposal(owner)
    _approve(owner, proposal)
    release = _accept(owner, proposal, view)
    state = RecoveryState.objects.get()
    enabled = services.resume(actor=owner, expected_version=state.version, expected_digest=release.digest)
    subject = config.create_record(actor=owner, revision_id=schema.pk, values={"private": "never export me"}, relations={})
    start = workflows.start(actor=owner, revision_id=revision.pk, subject_id=subject.pk,
                             expected_subject_version=1, command_id=uuid4())
    view = executions.preview(actor=owner, instance_id=start.instance_id, action="fixture.inspect",
                              inputs={"amount": 1})
    queued = executions.queue(actor=owner, instance_id=start.instance_id, action="fixture.inspect",
                               inputs=view["inputs"], approval_digest=view["approval_digest"], command_id=uuid4())
    claimed = executions.claim(actor=owner, execution_id=queued.pk, expected_version=queued.version)
    paused = services.pause_locally(owner_id=owner.pk, expected_version=enabled.version)
    with pytest.raises(ConfigurationError):
        executions.dispatch(actor=owner, execution_id=claimed.pk, expected_version=claimed.version, fence=claimed.fence)
    with pytest.raises(ConfigurationError):
        services.resume(actor=owner, expected_version=paused.version, expected_digest=release.digest)
    executions.cancel(actor=owner, execution_id=claimed.pk, expected_version=claimed.version)
    services.resume(actor=owner, expected_version=paused.version, expected_digest=release.digest)
    assert "never export me" not in canonical_json(services.export(actor=owner))


def test_owner_epoch_and_cli_private_export(owner, django_user_model, tmp_path):
    _seed(owner)
    proposal, view = _proposal(owner)
    _approve(owner, proposal)
    other = django_user_model.objects.create_superuser(username="replacement")
    recover_owner_locally(owner_id=other.pk, expected_epoch=1)
    with pytest.raises(PermissionDenied):
        _accept(owner, proposal, view)
    with pytest.raises(ConfigurationError):
        _accept(other, proposal, view)
    assert Publication.objects.count() == 1
    path = tmp_path / "archive.json"
    with pytest.raises(CommandError):
        call_command("configuration_recovery", "export", owner_id=other.pk, file=str(path))
    call_command("configuration_recovery", "export", owner_id=other.pk, file=str(path), confirm_local_operator=True)
    assert path.stat().st_mode & 0o077 == 0
    with pytest.raises(CommandError):
        call_command("configuration_recovery", "export", owner_id=other.pk, file=str(path), confirm_local_operator=True)


def test_owner_recovery_reestablishes_dispatch_fence(owner, django_user_model):
    release = _seed(owner)
    state = RecoveryState.objects.get()
    services.resume(actor=owner, expected_version=state.version, expected_digest=release.digest)
    other = django_user_model.objects.create_superuser(username="recovered")
    recover_owner_locally(owner_id=other.pk, expected_epoch=1)
    assert RecoveryState.objects.get().mode == "paused"
    with pytest.raises(ConfigurationError):
        services.require_dispatch()


def test_bootstrap_cannot_implicitly_accept_existing_artifacts(owner):
    _new_artifacts(owner)
    with pytest.raises(ConfigurationError):
        _seed(owner)
    assert not Release.objects.exists()


def test_archive_dependency_closure_verified_before_restore(owner):
    from copy import deepcopy
    from apps.configuration.codec import digest

    _seed(owner)
    _, revision = _new_artifacts(owner)
    snapshot = bundle.capture()
    bad = deepcopy(snapshot)
    bad["configuration"] = [row for row in bad["configuration"] if row["key"] != "recovery-test"]
    with pytest.raises(ConfigurationError):
        bundle.verify_snapshot(bad, installed=False)
    bad = deepcopy(snapshot)
    row = next(item for item in bad["workflows"] if item["id"] == revision.pk)
    graph = revision.graph
    graph["steps"]["wait"]["edges"]["continue"]["target"] = "missing"
    row["document"] = canonical_json(graph)
    row["digest"] = digest(graph)
    with pytest.raises(ConfigurationError):
        bundle.verify_snapshot(bad, installed=False)


def test_local_export_attribution(owner):
    from apps.governance.models import GovernanceEvent

    _seed(owner)
    services.export_locally(owner_id=owner.pk)
    assert GovernanceEvent.objects.filter(operation="recovery.export", origin="local_operator").exists()
