from uuid import uuid4
import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from apps.configuration.codec import ConfigurationError
from apps.demand import issue_drive_source as source, issue_drives
from apps.demand.models import Repository, IssueDriveBinding, Drive, IssueDriveSourceRequest
from apps.governance.services import bootstrap_owner

pytestmark = pytest.mark.django_db


@pytest.fixture
def selected(django_user_model):
    owner = django_user_model.objects.create_superuser(username="issue-owner")
    bootstrap_owner(actor=owner)
    repo = Repository.objects.create(provider="github-inventory-v1", external_id=12, name="arthexis/demo")
    return owner, repo


def capture(owner, repo, *, state="open", body="Implement change. Acceptance: tests pass."):
    lookup = source.lookup(actor=owner, locator="arthexis/demo#7")
    now = timezone.now()
    stamp = now.isoformat().replace("+00:00", "Z")
    doc = dict(request_id=lookup["request_id"], id=repo.external_id, name=repo.name,
               number=7, captured_at=stamp, issue=dict(id=123, repository_id=repo.external_id,
               number=7, title="Implement change", state=state, updated_at=stamp, body=body))
    source.finish(actor=owner, document=doc)
    return source.lookup(actor=owner, locator="https://github.com/arthexis/demo/issues/7")


def test_ingestion_reuses_native_drive(selected, django_user_model):
    owner, repo = selected
    result = capture(owner, repo)
    args = dict(actor=owner, locator="arthexis/demo#7", source_digest=result["source_digest"],
                product_revision_id=None, feature_id=None, criteria=["Tests pass"],
                constraints=["No bypass"], execution_mode="automatic", command_id=uuid4())
    preview = issue_drives.preview(actor=owner, locator=args["locator"], source_digest=args["source_digest"])
    assert preview["execution_authorized"] is False
    first = issue_drives.start(**args)
    assert first["pending_checkpoint"]
    assert issue_drives.start(**{**args, "command_id": uuid4()}) == first
    assert Drive.objects.count() == IssueDriveBinding.objects.count() == 1
    other = django_user_model.objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        source.lookup(actor=other, locator=args["locator"])
    IssueDriveSourceRequest.objects.update(status="closed")
    with pytest.raises(ConfigurationError):
        issue_drives.start(**args)


def test_locator_and_closed_source(selected):
    owner, repo = selected
    for bad in ("https://example.com/arthexis/demo/issues/7", "arthexis/demo#0", "other/demo#7"):
        with pytest.raises(ConfigurationError):
            source.lookup(actor=owner, locator=bad)
    result = capture(owner, repo, state="closed")
    with pytest.raises(ConfigurationError):
        issue_drives.preview(actor=owner, locator="arthexis/demo#7", source_digest=result["source_digest"])


def test_source_revision_checkpoint_and_stale_handoff(selected):
    from datetime import timedelta
    from uuid import UUID
    from apps.demand import drives, drive_operations
    from apps.demand.models import DriveAttempt, DriveCheckpoint

    owner, repo = selected
    initial = capture(owner, repo)
    args = dict(actor=owner, locator="arthexis/demo#7", source_digest=initial["source_digest"],
                product_revision_id=None, feature_id=None, criteria=["Tests pass"],
                constraints=["No bypass"], execution_mode="automatic", command_id=uuid4())
    first = issue_drives.start(**args)
    drive_id = UUID(first["drive_id"])
    attempt = DriveAttempt.objects.get(drive__key=drive_id)
    locator = dict(drive_id=str(drive_id), attempt_id=str(attempt.command_id), handoff_digest=attempt.digest)
    context = drive_operations.call(actor=owner, operation="arthexis_drive_context", arguments=locator)
    assert context["issue_source"]["source_digest"] == initial["source_digest"]
    assert context["issue_source"]["execution_mode"] == "automatic"
    assert context["story"]["constraints"] == ["No bypass"]
    report = dict(schema_version=1, command_id=str(uuid4()), handoff_digest=attempt.digest,
                  summary="Source reviewed", decision_summary="Continue", blockers=[],
                  criterion_observations=[], evidence_refs=[], next_action="continue")
    receipt = drives.record_checkpoint(actor=owner, attempt_id=attempt.command_id, report=report)
    assert receipt["verification"] == "unverified"
    assert drives.record_checkpoint(actor=owner, attempt_id=attempt.command_id, report=report) == receipt
    IssueDriveSourceRequest.objects.update(requested_at=timezone.now()-timedelta(minutes=6),
                                           captured_at=timezone.now()-timedelta(minutes=6))
    assert not drives.inspect(actor=owner, drive_id=drive_id)["context_current"]
    second = capture(owner, repo, body="Updated requirements. Acceptance: tests pass.")
    assert second["source_digest"] != initial["source_digest"]
    with pytest.raises(ConfigurationError):
        issue_drives.start(**args)
    updated = issue_drives.start(**{**args, "source_digest": second["source_digest"], "command_id": uuid4()})
    assert updated["drive_id"] == first["drive_id"]
    assert updated["pins"]["workflow_instance_id"] == first["pins"]["workflow_instance_id"]
    assert updated["pins"]["story_revision_id"] != first["pins"]["story_revision_id"]
    assert Drive.objects.count() == 1 and IssueDriveBinding.objects.count() == 2
    assert DriveCheckpoint.objects.count() == 1
    assert not drives.inspect(actor=owner, drive_id=drive_id)["context_current"]
    ids = {k: updated["pins"][k] for k in ("story_revision_id", "product_revision_id", "workflow_instance_id")}
    handoff = drives.prepare(actor=owner, **ids, expected_context_digest=updated["context_digest"],
                             expected_sequence=updated["sequence"], command_id=uuid4(), ttl_seconds=600)
    assert handoff["sequence"] == 2
    assert handoff["handoff"]["baseline_digest"] != attempt.document["baseline_digest"]


def test_missing_issue(selected):
    owner, repo = selected
    lookup = source.lookup(actor=owner, locator="arthexis/demo#7")
    result = source.finish(actor=owner, document=dict(request_id=lookup["request_id"],
        id=repo.external_id, name=repo.name, number=7, captured_at=timezone.now().isoformat(), issue=None))
    assert result == {"status": "missing", "source_digest": None}
    with pytest.raises(ConfigurationError):
        issue_drives.preview(actor=owner, locator="arthexis/demo#7", source_digest="a"*64)
