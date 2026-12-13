"""Observed tasks are never fake execution intents or provider authorization."""
from copy import deepcopy
from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, canonical_json
from apps.demand import inventory, strategic_links, strategy
from apps.demand.models import Repository
from apps.workflows import external_observations as external, monitor
from apps.workflows.definitions import WorkflowConflict
from apps.workflows.models import ActionIntent, Execution, ExecutionObservation, ExternalExecution, Transition
from tests.apps.workflows.test_monitor import work  # noqa: F401

pytestmark = pytest.mark.django_db(transaction=True)


def stamp(value):
    return value.isoformat().replace("+00:00", "Z")


@pytest.fixture
def pilot(work):
    owner, _, instance = work
    repo = {"id": 123, "name": "example/engine", "visibility": "public",
            "archived": False, "default_branch": "main"}
    doc = {"schema_version": 1, "source": "owner-attested-github-inventory", "owner": "example",
           "captured_on": timezone.now().date().isoformat(), "repositories": [repo],
           "issues": [], "pull_requests": []}
    v = inventory.preview(actor=owner, document=doc)
    inventory.commit(actor=owner, document=doc, expected_digest=v["digest"])
    r = Repository.objects.get(external_id=123, provider=inventory.PROVIDER)
    strategy.revise(actor=owner, key="pilot", kind="initiative", parent_id=None, expected_revision=0,
                    title="Pilot", outcome="Verify runtime", criteria=[], constraints=[],
                    lifecycle="in_progress", product_revision_ids=[], command_id=uuid4())
    strategic_links.replace(actor=owner, key="pilot", revision=1, expected_link_revision=0,
                            links=[{"kind": "repository", "target_id": r.pk},
                                   {"kind": "workflow", "target_id": instance}],
                            reason="Reviewed association", command_id=uuid4())
    now = timezone.now()
    return owner, instance, {
        "schema_version": 1, "provenance": external.PROVENANCE, "provider": external.PROVIDER,
        "node": "gway-001", "task_id": "a"*32, "repository_id": 123, "repository": "example/engine",
        "captured_at": stamp(now - timedelta(minutes=3)), "source_time": stamp(now - timedelta(minutes=4)),
        "availability": "observed", "state": "running", "stage": "compute", "reason": "", "diagnostic": "",
        "receipt_sha256": None, "exit_code": None, "cleanup_verified": None,
        "metrics": {"launch_attempts": 1, "worker_cpu_percent": 100, "worker_memory_bytes": 2147483648},
    }


def args(pilot, document=None):
    owner, instance, original = pilot
    return {"actor": owner, "instance_id": instance, "occurrence": 1,
            "document": original if document is None else document}


def record(pilot, document=None):
    kw = args(pilot, document)
    v = external.preview(**kw)
    return external.commit(**kw, expected_digest=v["approval_digest"])


def failure(pilot):
    doc = deepcopy(pilot[2])
    now = timezone.now()
    doc.update(captured_at=stamp(now-timedelta(minutes=1)), source_time=stamp(now-timedelta(minutes=2)),
               state="failed", stage="failed", reason="compute_exit_nonzero",
               diagnostic="bigdecimal-declaration-conflict", receipt_sha256="b"*64,
               exit_code=1, cleanup_verified=True)
    return doc


def test_running_failure_replay_and_read_parity(pilot):
    owner, instance, _ = pilot
    first = record(pilot)
    assert record(pilot)["replayed"]
    assert first["sequence"] == 1
    before = monitor.snapshot(actor=owner, instance_id=instance)
    second = record(pilot, failure(pilot))
    after = monitor.snapshot(actor=owner, instance_id=instance)
    assert second["sequence"] == 2 and before["cursor"] != after["cursor"]
    assert before["step"] == after["step"] and before["sequence"] == after["sequence"] == 1
    task = after["external_executions"][0]
    assert task["last_observed"]["state"] == "failed" and task["freshness"] == "current"
    assert task["history"][0]["document"]["receipt_sha256"] == "b"*64
    assert task["history"][1]["document"]["state"] == "running"
    assert record(pilot)["replayed"]  # exact old observation is harmless
    assert ExecutionObservation.objects.count() == 2 and ExternalExecution.objects.count() == 1
    assert not Execution.objects.exists() and not ActionIntent.objects.exists()
    assert Transition.objects.count() == 1
    assert not Repository.objects.get(external_id=123).enabled
    from arthexis.workbench_workflows import workflow_detail
    assert workflow_detail(actor=owner, instance_id=instance) == after


def test_conflicts_and_strict_normalization(pilot, django_user_model):
    owner, instance, doc = pilot
    view = external.preview(**args(pilot))
    with pytest.raises(WorkflowConflict):
        external.commit(**args(pilot), expected_digest="0"*64)
    assert not ExternalExecution.objects.exists()
    record(pilot)
    for changes in ({"node": "../root"}, {"repository_id": 999}, {"repository": "example/other"},
                    {"metrics": {"raw_log": "secret"}}, {"state": ["running"]},
                    {"target": "/private/path"}, {"cleanup_verified": True}):
        with pytest.raises((ConfigurationError, WorkflowConflict)):
            external.preview(**args(pilot, doc | changes))
    with pytest.raises(WorkflowConflict):
        external.preview(**args(pilot, doc | {"metrics": {}}))
    with pytest.raises(WorkflowConflict):
        external.preview(**(args(pilot) | {"occurrence": 2}))
    record(pilot, failure(pilot))
    newer = doc | {"captured_at": stamp(timezone.now()), "source_time": stamp(timezone.now()-timedelta(seconds=1))}
    with pytest.raises(WorkflowConflict):
        external.preview(**args(pilot, newer))
    other = django_user_model.objects.create_superuser(username="other")
    with pytest.raises(PermissionDenied):
        external.preview(**(args(pilot) | {"actor": other}))
    assert ExecutionObservation.objects.count() == 2
    assert view["provider_authority"] is False


def test_unreachable_stale_and_unknown_preserve_last_state(pilot, monkeypatch):
    owner, instance, doc = pilot
    record(pilot)
    record(pilot, failure(pilot))
    unknown = doc | {"captured_at": stamp(timezone.now()), "source_time": None, "availability": "unreachable",
                     "state": None, "stage": None, "metrics": {}}
    record(pilot, unknown)
    task = monitor.snapshot(actor=owner, instance_id=instance)["external_executions"][0]
    assert task["freshness"] == "unreachable" and task["last_observed"]["state"] == "failed"
    assert task["sequence"] == 3
    # A later check can re-observe the exact same producer revision.
    next_time = timezone.now()+timedelta(seconds=1)
    monkeypatch.setattr(timezone, "now", lambda: next_time)
    old = task["last_observed"]
    latest = old | {"captured_at": stamp(next_time)}
    record(pilot, latest)
    monkeypatch.setattr(timezone, "now", lambda: next_time+timedelta(minutes=6))
    assert monitor.snapshot(actor=owner, instance_id=instance)["external_executions"][0]["freshness"] == "stale"


def test_admin_preview_csrf_and_drilldown(pilot, django_user_model):
    owner, instance, document = pilot
    c = Client(enforce_csrf_checks=True)
    url = reverse("admin:workflow-observation", args=(instance,))
    monitor_url = reverse("admin:workflow-monitor", args=(instance,))
    body = {"phase": "preview", "occurrence": 1, "document": canonical_json(document)}
    assert c.post(url, body).status_code == 403
    c.force_login(django_user_model.objects.create_superuser(username="other-owner"))
    assert c.get(monitor_url).status_code == 403
    c.force_login(owner)
    assert c.get(monitor_url).status_code == 200
    assert c.post(url, body).status_code == 403
    body["csrfmiddlewaretoken"] = c.cookies["csrftoken"].value
    res = c.post(url, body)
    assert res.status_code == 200 and not ExternalExecution.objects.exists()
    body.update(phase="commit", expected_digest=res.context["preview"]["approval_digest"])
    assert c.post(url, body).status_code == 302
    res = c.get(monitor_url)
    assert res.status_code == 200 and b"Observed external executions" in res.content
    assert b"owner-attested-agentops-v1" in res.content and b"gway-001" in res.content
    assert b"private/path" not in res.content
    assert "no-store" in res["Cache-Control"]


def test_normalize_producer_receipt_and_identity(pilot):
    import hashlib
    import json

    doc = pilot[2]
    receipt = {"task_id": doc["task_id"], "repository": doc["repository"], "state": "failed",
               "workspace_digest": "c"*64, "request_digest": "d"*64, "cleanup_verified": True,
               "error": "compute_exit_nonzero", "exit_code": 1}
    raw = {"operation": "compute", "task_id": doc["task_id"], "compute_repository": doc["repository"],
           "state": "failed", "stage": "failed", "updated_at": (timezone.now()-timedelta(seconds=2)).timestamp(),
           "compute_workspace": "c"*64, "error": "compute_exit_nonzero", "compute_receipt": receipt,
           "compute_receipt_sha256": hashlib.sha256(json.dumps(receipt, sort_keys=True).encode()).hexdigest(),
           "target": "/private/workspace", "policy": {"worker_cpu_percent": 100}, "launch_attempts": 1}
    kw = {k: doc[k] for k in ("node", "task_id", "repository_id", "repository")}
    kw["captured_at"] = stamp(timezone.now())
    result = external.normalize_task_status(status=raw, **kw)
    assert result["receipt_sha256"] == raw["compute_receipt_sha256"] and result["exit_code"] == 1
    assert "/private" not in canonical_json(result)
    for change in ({"compute_receipt_sha256": "0"*64}, {"task_id": "f"*32},
                   {"compute_repository": "example/other"}, {"updated_at": float("inf")},
                   {"compute_receipt": receipt | {"cleanup_verified": False}}):
        with pytest.raises(ConfigurationError):
            external.normalize_task_status(status=raw | change, **kw)
    # A failure before the executable starts may have no exit code.
    proof = {k: v for k, v in receipt.items() if k != "exit_code"}
    raw.update(compute_receipt=proof,
               compute_receipt_sha256=hashlib.sha256(json.dumps(proof, sort_keys=True).encode()).hexdigest())
    assert external.normalize_task_status(status=raw, **kw)["exit_code"] is None
