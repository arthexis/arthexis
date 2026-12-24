"""Owner browser adapter acceptance against the same canonical Drive ledger."""
import json

import pytest
from django.test import Client
from django.urls import reverse

from apps.demand import drive_operations, drives
from apps.demand.models import DriveAttempt, StrategicRevision
from tests.apps.demand.test_drives import checkpoint, context
from tests.apps.workflows.test_services import setup

pytestmark = pytest.mark.django_db


def test_story_prepare_inspect_and_continue(setup):
    ctx, started = context(setup, "arthexis")
    owner = ctx["actor"]
    client = Client()
    client.force_login(owner)
    item_id = StrategicRevision.objects.get(pk=ctx["story_revision_id"]).item_id
    url = reverse("admin:demand-drive-story", args=[item_id])
    page = client.get(url)
    assert page.status_code == 200
    assert "no-store" in page["Cache-Control"]
    args = page.context["choices"][0]["arguments"]
    assert DriveAttempt.objects.count() == 0
    prepared = client.post(url, {"arguments": args}, follow=True)
    assert prepared.status_code == 200
    assert b"https://chatgpt.com/" in prepared.content
    assert b"Drive in Chat" in prepared.content
    handoff = drive_operations.call(actor=owner, operation="arthexis_drive_prepare",
                                    arguments=json.loads(args))
    assert prepared.context["prompt"] == handoff["prompt"]
    assert DriveAttempt.objects.count() == 1
    assert client.get(url).context["choices"][0]["preview"]["sequence"] == 1
    assert client.get(url).context["choices"][0]["preview"]["pending_checkpoint"]
    saved = drives.record_checkpoint(**checkpoint(ctx, handoff, started.pk))
    assert saved["inspect_path"] == reverse("admin:demand-drive-inspect", args=[handoff["drive_id"]])
    assert handoff["drive_id"] in saved["continue_prompt"]
    ops_url = reverse("admin:demand-drive-operations")
    manual = client.post(ops_url, {"operation": "arthexis_drive_inspect",
                                   "arguments": json.dumps({"drive_id": handoff["drive_id"]})})
    assert manual.status_code == 200
    assert json.loads(manual.context["result"])["checkpoint"] == saved
    inspected = client.get(reverse("admin:demand-drive-inspect", args=[handoff["drive_id"]]))
    assert b"Work inspected." in inspected.content
    assert not inspected.context["prompt"]
    next_args = client.get(url).context["choices"][0]["arguments"]
    continued = client.post(url, {"arguments": next_args}, follow=True)
    assert continued.context["result"]["sequence"] == 2
    assert continued.context["result"]["drive_id"] == handoff["drive_id"]
    assert DriveAttempt.objects.count() == 2

    # External attribution must not change the history cursor.
    detail = saved["inspect_path"]
    page = client.get(detail, {"after": "1", "utm_source": "chatgpt.com"})
    assert page.status_code == 200
    assert [row["sequence"] for row in page.context["history"]["attempts"]] == [2]
    for query in (
        "after=0&after=1", "after=-1", "after=bad", "after=", "after=2147483648",
        "after=10000000000", "after=1_0", "next=/", "utm_authority=owner",
    ):
        assert client.get(f"{detail}?{query}").status_code == 400
    assert DriveAttempt.objects.count() == 2


def test_drive_owner_and_csrf(setup, django_user_model):
    ctx, _ = context(setup, "imago")
    item_id = StrategicRevision.objects.get(pk=ctx["story_revision_id"]).item_id
    url = reverse("admin:demand-drive-story", args=[item_id])
    client = Client(enforce_csrf_checks=True)
    client.force_login(ctx["actor"])
    page = client.get(url)
    assert page.status_code == 200
    assert client.post(url, {"arguments": page.context["choices"][0]["arguments"]}).status_code == 403
    other = django_user_model.objects.create_superuser(username="other-drive")
    client.force_login(other)
    assert client.get(url).status_code == 403
    assert DriveAttempt.objects.count() == 0
