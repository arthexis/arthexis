"""Governed archive, decision projection and Drive integration acceptance."""
from uuid import UUID
import pytest
from django.core.exceptions import PermissionDenied
from django.test import Client
from django.urls import reverse

from apps.demand import drives, drive_operations, mausoleum
from apps.demand.models import MausoleumEpitaph, StrategicRevision, DriveAttempt
from apps.governance.services import GovernanceConflict
from tests.apps.demand.test_drives import context, prepare_args
from tests.apps.workflows.test_services import setup

pytestmark = pytest.mark.django_db


def test_curated_archive_and_revision_bound_disposition(setup, django_user_model):
    ctx, _ = context(setup, "mausoleum")
    actor = ctx["actor"]
    story = ctx["story_revision_id"]
    mausoleum.install_seeds(actor=actor)
    mausoleum.install_seeds(actor=actor)
    assert MausoleumEpitaph.objects.count() == 7
    assert drives.preview(**ctx)["mausoleum"] == []
    mausoleum.revise_proposal(actor=actor, story_id=story, expected=0,
                              labels=["gway-agent-ops", "issue-level locking"], context="")
    assert drives.preview(**ctx)["mausoleum"] == []
    mausoleum.revise_proposal(actor=actor, story_id=story, expected=1,
                              labels=["only one job per repo"], context="Independent issues")
    old = prepare_args(ctx)
    warning = drives.preview(**ctx)["mausoleum"][0]
    assert warning["entry"]["key"] == "repo-wide-reservation"
    assert warning["disposition"] == "advisory"
    mausoleum.dispose(actor=actor, story_id=story, token=warning["dismissal_token"],
                     disposition="dismissed", reason="")
    with pytest.raises(GovernanceConflict, match="context changed"):
        drives.prepare(**old)
    current = drives.preview(**ctx)
    assert current["mausoleum"][0]["disposition"] == "dismissed"
    assert current == drives.preview(**ctx)
    handoff = drives.prepare(**prepare_args(ctx))
    result = drive_operations.call(actor=actor, operation="arthexis_drive_context", arguments={
        "drive_id": handoff["drive_id"], "attempt_id": handoff["handoff"]["attempt_id"],
        "handoff_digest": handoff["handoff_digest"],
    })
    assert result["mausoleum"] == current["mausoleum"]
    assert result["execution_authorized"] is False
    row = next(r for r in mausoleum.archive(actor=actor) if r.key == "repo-wide-reservation")
    mausoleum.publish(actor=actor, expected=row.number, document={**row.document, "why": "New evidence."})
    assert drives.preview(**ctx)["mausoleum"][0]["disposition"] == "advisory"
    with pytest.raises(GovernanceConflict, match="context changed"):
        drives.context(actor=actor, drive_id=UUID(handoff["drive_id"]),
                       attempt_id=UUID(handoff["handoff"]["attempt_id"]), handoff_digest=handoff["handoff_digest"])
    other = django_user_model.objects.create_superuser(username="other-mausoleum")
    with pytest.raises(PermissionDenied):
        mausoleum.archive(actor=other)
    with pytest.raises(PermissionDenied):
        drives.preview(**{**ctx, "actor": other})


def test_workbench_archive_refine_and_dismissal(setup, django_user_model):
    ctx, _ = context(setup, "mausoleum-web")
    owner = ctx["actor"]
    client = Client()
    client.force_login(owner)
    archive_url = reverse("admin:workbench-mausoleum")
    assert client.post(archive_url, {"action": "seed"}, follow=True).status_code == 200
    item_id = StrategicRevision.objects.get(pk=ctx["story_revision_id"]).item_id
    refine_url = reverse("admin:demand-mausoleum-refine", args=[item_id])
    story_url = reverse("admin:demand-drive-story", args=[item_id])
    response = client.post(refine_url, {"action": "proposal", "story_revision": ctx["story_revision_id"],
        "expected": 0, "labels": "global freeze", "context": "Compatible update"}, follow=True)
    assert response.status_code == 200
    assert b"The Freeze That Froze the Rollout" in response.content
    warning = response.context["refined"]["warnings"][0]
    response = client.post(refine_url, {"action": "disposition", "story_revision": ctx["story_revision_id"],
        "token": warning["dismissal_token"], "disposition": "dismissed", "reason": ""}, follow=True)
    assert b"The Freeze That Froze the Rollout" not in response.content
    assert b"lesson dismissed" in response.content
    assert DriveAttempt.objects.count() == 0
    client.force_login(django_user_model.objects.create_superuser(username="other-mausoleum-web"))
    assert client.get(archive_url).status_code == 403
    assert client.get(story_url).status_code == 403
