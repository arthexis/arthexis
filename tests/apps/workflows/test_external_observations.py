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


def test_blocked_recover_retry_chain_and_metrics(pilot, monkeypatch):
    from apps.workflows import failure_recovery as recovery, services
    from apps.workflows.models import FailureRecovery

    owner, instance, _ = pilot
    record(pilot)
    record(pilot, failure(pilot))
    def snapshot():
        return monitor.snapshot(actor=owner, instance_id=instance)
    def route():
        return services.preview_transition(actor=owner, instance_id=instance, outcome="continue")
    assert snapshot()["operational"]["state"] == "blocked"
    assert snapshot()["operational"]["by_cause"] == [{"cause": "bigdecimal-declaration-conflict", "count": 1}]
    with pytest.raises(WorkflowConflict):
        route()
    def correct(execution_id):
        kw = dict(actor=owner, instance_id=instance, execution_id=execution_id,
                  correction="source-fixed", reference="commit:"+"e"*40)
        view = recovery.preview(**kw)
        with pytest.raises(WorkflowConflict):
            recovery.commit(**kw, expected_digest="0"*64)
        a = recovery.commit(**kw, expected_digest=view["approval_digest"])
        assert recovery.commit(**kw, expected_digest=view["approval_digest"])["replayed"]
        return a["recovery_id"]
    first = correct(snapshot()["operational"]["failures"][0]["execution_id"])
    assert snapshot()["operational"]["state"] == "ready_for_retry"
    assert snapshot()["sequence"] == 1
    with pytest.raises(WorkflowConflict):
        route()
    now = timezone.now()+timedelta(seconds=5)
    monkeypatch.setattr(timezone, "now", lambda: now)
    other = failure(pilot) | {"task_id": "c"*32, "captured_at": stamp(now), "source_time": stamp(now),
                            "state": "succeeded", "stage": "succeeded", "reason": "", "diagnostic": "",
                            "exit_code": 0, "receipt_sha256": "c"*64}
    record(pilot, other)
    assert snapshot()["operational"]["state"] == "ready_for_retry"
    retry = other | {"task_id": "d"*32, "retry_of": first, "state": "failed", "stage": "failed",
                     "reason": "compute_exit_nonzero", "diagnostic": "bigdecimal-declaration-conflict",
                     "exit_code": 1, "receipt_sha256": "d"*64}
    second_task = record(pilot, retry)["execution_id"]
    assert snapshot()["operational"]["state"] == "blocked"
    assert snapshot()["operational"]["failure_count"] == 2
    assert snapshot()["operational"]["by_cause"][0]["count"] == 2
    assert record(pilot, retry)["replayed"]
    second = correct(second_task)
    assert snapshot()["operational"]["state"] == "ready_for_retry"
    now += timedelta(seconds=5)
    success = other | {"task_id": "f"*32, "retry_of": second, "source_time": stamp(now),
                       "captured_at": stamp(now), "receipt_sha256": "f"*64}
    with pytest.raises(WorkflowConflict):
        record(pilot, success | {"retry_of": first})
    record(pilot, success)
    assert snapshot()["operational"]["state"] == "verified_success"
    intent = route()
    services.transition(actor=owner, instance_id=instance, outcome="continue", expected_version=intent["version"],
                        expected_subject_version=intent["subject_version"], approval_digest=intent["approval_digest"],
                        command_id=uuid4())
    v = snapshot()
    assert v["sequence"] == 2 and v["operational"]["failure_count"] == 2
    assert v["operational"]["state"] == "waiting" and v["operational"]["recovered_count"] == 2
    assert FailureRecovery.objects.count() == 2 and Transition.objects.count() == 2
    assert not ActionIntent.objects.exists() and not Execution.objects.exists()
    with pytest.raises(ConfigurationError):
        FailureRecovery.objects.all().update(correction="other-reviewed")


def test_recovery_admin_preview_and_commit(pilot, django_user_model):
    owner, instance, _ = pilot
    from apps.workflows.models import FailureRecovery

    execution_id = record(pilot, failure(pilot))["execution_id"]
    c = Client(enforce_csrf_checks=True)
    url = reverse("admin:workflow-recovery", args=(instance,))
    monitor_url = reverse("admin:workflow-monitor", args=(instance,))
    body = {"phase": "preview", "execution_id": execution_id, "correction": "source-fixed"}
    c.force_login(django_user_model.objects.create_superuser(username="recovery-other"))
    assert c.post(url, body).status_code == 403
    c.force_login(owner)
    page = c.get(monitor_url)
    assert b"Blocked" in page.content and b"bigdecimal-declaration-conflict" in page.content
    assert c.post(url, body).status_code == 403
    body["csrfmiddlewaretoken"] = c.cookies["csrftoken"].value
    res = c.post(url, body)
    assert res.status_code == 200 and not FailureRecovery.objects.exists()
    body.update(phase="commit", expected_digest=res.context["preview"]["approval_digest"])
    assert c.post(url, body).status_code == 302
    assert b"Ready for retry" in c.get(monitor_url).content
    assert FailureRecovery.objects.count() == 1


def test_cancelled_retry_is_reviewable_and_not_counted_as_failure(pilot, monkeypatch):
    from apps.workflows import failure_recovery as recovery

    owner, instance, _ = pilot
    cancelled = failure(pilot) | {"state": "cancelled", "stage": "cancelled", "reason": "cancelled",
                                 "diagnostic": "cancelled", "exit_code": None}
    task = record(pilot, cancelled)["execution_id"]
    before = monitor.snapshot(actor=owner, instance_id=instance)["operational"]
    assert before["state"] == "blocked" and before["cancelled_count"] == 1
    assert before["failure_count"] == 0 and before["by_cause"] == []
    kw = dict(actor=owner, instance_id=instance, execution_id=task, correction="other-reviewed")
    view = recovery.preview(**kw)
    reviewed = recovery.commit(**kw, expected_digest=view["approval_digest"])
    now = timezone.now()+timedelta(seconds=5)
    monkeypatch.setattr(timezone, "now", lambda: now)
    result = cancelled | {"state": "succeeded", "stage": "succeeded", "reason": "", "diagnostic": "",
                          "exit_code": 0, "receipt_sha256": "c"*64, "task_id": "c"*32,
                          "retry_of": reviewed["recovery_id"], "captured_at": stamp(now), "source_time": stamp(now)}
    record(pilot, result)
    after = monitor.snapshot(actor=owner, instance_id=instance)["operational"]
    assert after["state"] == "verified_success" and after["failure_count"] == 0
    assert after["cancelled_count"] == 1 and after["failures"][0]["recovery"]["seconds_to_review"] >= 0


def test_queue_wait_resume_does_not_count_as_failure(pilot, monkeypatch):
    from apps.workflows import services

    owner, instance, doc = pilot
    now = timezone.now()
    def observe(state, reason=""):
        nonlocal now
        now += timedelta(seconds=1)
        monkeypatch.setattr(timezone, "now", lambda: now)
        current = doc | {"state": state, "stage": state, "reason": reason,
                         "captured_at": stamp(now), "source_time": stamp(now)}
        record(pilot, current)
        result = monitor.snapshot(actor=owner, instance_id=instance)
        assert result["operational"]["failure_count"] == 0
        assert result["sequence"] == 1 and result["status"] == "active"
        with pytest.raises(WorkflowConflict):
            services.preview_transition(actor=owner, instance_id=instance, outcome="continue")
        return result["operational"]["state"]
    assert observe("queued") == "queued"
    assert observe("waiting_resources", "resource_load") == "waiting_resources"
    client = Client()
    client.force_login(owner)
    page = client.get(reverse("admin:workflow-monitor", args=(instance,)))
    assert page.status_code == 200 and b"Waiting for resources" in page.content
    assert b"resource_load" in page.content
    assert observe("running") == "in_progress"
    now += timedelta(minutes=6)
    assert monitor.snapshot(actor=owner, instance_id=instance)["operational"]["state"] == "unknown"
    assert ExternalExecution.objects.count() == 1 and ExecutionObservation.objects.count() == 3
    assert not ActionIntent.objects.exists() and not Execution.objects.exists()


def test_normalizer_exposes_only_allowlisted_resource_pressure(pilot):
    doc = pilot[2]
    raw = {"operation": "compute", "task_id": doc["task_id"], "compute_repository": doc["repository"],
           "state": "waiting_resources", "stage": "waiting_resources", "pressure": "load",
           "updated_at": (timezone.now()-timedelta(seconds=1)).timestamp()}
    kw = {k: doc[k] for k in ("node", "task_id", "repository_id", "repository")}
    kw["captured_at"] = stamp(timezone.now())
    assert external.normalize_task_status(status=raw, **kw)["reason"] == "resource_load"
    assert external.normalize_task_status(status=raw | {"pressure": "/private"}, **kw)["reason"] == "resource_pressure"
    assert external.normalize_task_status(status=raw | {"state": "running", "stage": "compute"}, **kw)["reason"] == ""


def test_private_refresh_contract_and_manual_provenance_fence(pilot, monkeypatch, django_user_model):
    from apps.workflows import observation_refresh as refresh

    owner, instance, doc = pilot
    first = record(pilot)
    execution_id = first["execution_id"]
    kw = dict(actor=owner, execution_id=execution_id)
    now = timezone.now()
    monkeypatch.setattr(timezone, "now", lambda: now)
    plan = refresh.candidate(**kw)
    assert plan["operation"] == "agentops.task_status" and plan["timeout_seconds"] == 15
    other = django_user_model.objects.create_superuser(username="refresh-other")
    with pytest.raises(PermissionDenied):
        refresh.candidate(actor=other, execution_id=execution_id)
    receipt = dict(request_id="c"*32, node=doc["node"], task_id=doc["task_id"],
                   repository=doc["repository"], captured_at=stamp(now), availability="observed",
                   status=dict(operation="compute", task_id=doc["task_id"],
                               compute_repository=doc["repository"], state="waiting_resources",
                               stage="waiting_resources", pressure="memory",
                               updated_at=(now-timedelta(seconds=1)).timestamp(), raw_log="private"))
    def accept(value, tail=plan["expected_tail"]):
        return refresh.accept_gateway_receipt(**kw, expected_tail=tail, receipt=value)
    for bad in (receipt | {"node": "gway-002"}, receipt | {"status": receipt["status"] | {"task_id": "b"*32}},
                receipt | {"status": receipt["status"] | {"raw_log": "x"*20000}},
                receipt | {"captured_at": stamp(now-timedelta(minutes=6))}):
        with pytest.raises((ConfigurationError, WorkflowConflict)):
            accept(bad)
    with pytest.raises(WorkflowConflict):
        accept(receipt, "0"*64)
    saved = accept(receipt)
    assert saved["sequence"] == 2 and accept(receipt)["replayed"]
    assert refresh.candidate(**kw) is None
    task = monitor.snapshot(actor=owner, instance_id=instance)["external_executions"][0]
    assert task["provenance"] == external.AUTHENTICATED_PROVENANCE
    assert task["last_observed"]["reason"] == "resource_memory"
    assert "private" not in canonical_json(task)
    with pytest.raises(ConfigurationError):
        external.preview(**args(pilot, task["last_observed"]))
    with pytest.raises(WorkflowConflict):
        accept(receipt | {"status": receipt["status"] | {"pressure": "disk"}})
    now += timedelta(seconds=61)
    plan2 = refresh.candidate(**kw)
    outage = receipt | {"request_id": "d"*32, "captured_at": stamp(now),
                        "availability": "unreachable", "status": None}
    accept(outage, plan2["expected_tail"])
    assert monitor.snapshot(actor=owner, instance_id=instance)["operational"]["state"] == "unknown"
    now += timedelta(seconds=61)
    assert refresh.candidate(**kw) is None
    now += timedelta(seconds=60)
    plan3 = refresh.candidate(**kw)
    resumed = receipt | {"request_id": "e"*32, "captured_at": stamp(now),
                         "status": receipt["status"] | {"state": "running", "stage": "compute",
                                                       "updated_at": (now-timedelta(seconds=1)).timestamp()}}
    accept(resumed, plan3["expected_tail"])
    assert monitor.snapshot(actor=owner, instance_id=instance)["operational"]["state"] == "in_progress"
    assert ExecutionObservation.objects.count() == 4 and not ActionIntent.objects.exists()
    assert not Execution.objects.exists() and Transition.objects.count() == 1
    import hashlib
    import json

    now += timedelta(seconds=61)
    plan4 = refresh.candidate(**kw)
    proof = dict(task_id=doc["task_id"], repository=doc["repository"],
                 state="succeeded", workspace_digest="f"*64, request_digest="1"*64,
                 cleanup_verified=True, error=None, exit_code=0)
    terminal = receipt | {"request_id": "f"*32, "captured_at": stamp(now),
                          "status": dict(operation="compute", task_id=doc["task_id"],
                                         compute_repository=doc["repository"], state="succeeded",
                                         stage="succeeded", updated_at=(now-timedelta(seconds=1)).timestamp(),
                                         compute_workspace="f"*64, error=None, compute_receipt=proof,
                                         compute_receipt_sha256=hashlib.sha256(
                                             json.dumps(proof, sort_keys=True).encode()).hexdigest())}
    with pytest.raises(ConfigurationError):
        accept(terminal | {"status": terminal["status"] | {"compute_receipt_sha256": "0"*64}},
               plan4["expected_tail"])
    accept(terminal, plan4["expected_tail"])
    assert monitor.snapshot(actor=owner, instance_id=instance)["operational"]["state"] == "verified_success"
    now += timedelta(minutes=3)
    assert refresh.candidate(**kw) is None
    assert ExecutionObservation.objects.count() == 5


def test_owner_bound_refresh_relay(pilot, django_user_model):
    import json
    from apps.governance.services import link_account, revoke_account
    from apps.integrations.drive_provider import invoke

    owner, instance, doc = pilot
    first = record(pilot)
    execution_id = first["execution_id"]
    principal = "a"*24
    account = link_account(actor=owner, provider="gway-remote", subject=principal)
    def call(name, args, scope="execute", subject=principal):
        return invoke(principal=subject, scope=scope, name="arthexis_observation_"+name, arguments=args)
    locator = {"execution_id": execution_id}
    with pytest.raises(PermissionDenied):
        call("plan", locator, "read", "b"*24)
    plan = call("plan", locator, "read")["plan"]
    assert plan["task_id"] == doc["task_id"] and plan["expected_tail"] == first["digest"]
    now = timezone.now()
    receipt = dict(request_id="d"*32, node=doc["node"], task_id=doc["task_id"],
                   repository=doc["repository"], captured_at=stamp(now), availability="observed",
                   status=dict(operation="compute", task_id=doc["task_id"],
                               compute_repository=doc["repository"], state="waiting_resources",
                               stage="waiting_resources", pressure="memory",
                               updated_at=(now-timedelta(seconds=1)).timestamp()))
    enriched = dict(locator, expected_tail=plan["expected_tail"], receipt_json=json.dumps(receipt))
    with pytest.raises(PermissionDenied):
        call("refresh", enriched, "read")
    with pytest.raises(ConfigurationError):
        call("refresh", locator)
    result = call("refresh", enriched)
    assert result["outcome"] == "recorded" and result["sequence"] == 2
    assert call("plan", locator, "read")["plan"] is None
    task = monitor.snapshot(actor=owner, instance_id=instance)["external_executions"][0]
    assert task["provenance"] == external.AUTHENTICATED_PROVENANCE
    assert task["last_observed"]["reason"] == "resource_memory"
    assert not ActionIntent.objects.exists() and not Execution.objects.exists()
    revoke_account(actor=owner, account_id=account.pk, expected_version=1)
    with pytest.raises(PermissionDenied):
        call("refresh", enriched)


def test_owner_migration_preserves_observation_tail_and_terminal_receipt(pilot):
    import hashlib
    import json

    from apps.governance.models import OwnerState
    from apps.governance.services import link_account, migrate_gway_operator_association
    from apps.integrations.drive_provider import invoke

    owner, instance, doc = pilot
    first = record(pilot)
    locator = {"execution_id": first["execution_id"]}
    prior = list(ExecutionObservation.objects.order_by("pk").values())
    account = link_account(actor=owner, provider="gway-remote", subject="a"*24)

    def call(subject, name, arguments, scope="read"):
        return invoke(principal=subject, scope=scope,
                      name="arthexis_observation_"+name, arguments=arguments)

    plan = call(account.subject, "plan", locator)["plan"]
    replacement = migrate_gway_operator_association(
        actor=owner, account_id=account.pk, expected_epoch=account.owner_epoch,
        expected_version=account.version, replacement_subject="b"*24)
    assert OwnerState.objects.get(pk=1).epoch == account.owner_epoch
    assert list(ExecutionObservation.objects.order_by("pk").values()) == prior
    with pytest.raises(PermissionDenied):
        call(account.subject, "plan", locator)
    updated = call(replacement.subject, "plan", locator)["plan"]
    assert updated["expected_tail"] == plan["expected_tail"] == first["digest"]
    assert updated["task_id"] == doc["task_id"]
    now = timezone.now()
    proof = dict(task_id=doc["task_id"], repository=doc["repository"],
                 state="failed", workspace_digest="f"*64, request_digest="1"*64,
                 cleanup_verified=True, error="compute_exit_nonzero", exit_code=1)
    digest = hashlib.sha256(json.dumps(proof, sort_keys=True).encode()).hexdigest()
    receipt = dict(request_id="f"*32, node=doc["node"], task_id=doc["task_id"],
                   repository=doc["repository"], captured_at=stamp(now), availability="observed",
                   status=dict(operation="compute", task_id=doc["task_id"],
                               compute_repository=doc["repository"], state="failed", stage="failed",
                               updated_at=(now-timedelta(seconds=1)).timestamp(),
                               compute_workspace="f"*64, error="compute_exit_nonzero",
                               compute_receipt=proof, compute_receipt_sha256=digest))
    enriched = dict(locator, expected_tail=updated["expected_tail"], receipt_json=json.dumps(receipt))
    with pytest.raises(PermissionDenied):
        call(replacement.subject, "refresh", enriched)
    with pytest.raises(PermissionDenied):
        call(account.subject, "refresh", enriched, "execute")
    result = call(replacement.subject, "refresh", enriched, "execute")
    assert result["sequence"] == 2
    assert list(ExecutionObservation.objects.order_by("pk").values())[:1] == prior
    task = monitor.snapshot(actor=owner, instance_id=instance)["external_executions"][0]
    assert task["last_observed"]["state"] == "failed"
    assert task["last_observed"]["receipt_sha256"] == digest
    assert task["provenance"] == external.AUTHENTICATED_PROVENANCE
    assert len(task["history"]) == 2
    assert not ActionIntent.objects.exists() and not Execution.objects.exists()


def test_stable_operator_reconnect_requires_no_association_change(pilot):
    from apps.governance.models import ExternalAccount, OwnerState
    from apps.governance.services import link_account
    from apps.integrations.drive_provider import invoke

    owner, _, doc = pilot
    first = record(pilot)
    stable = "a"*24
    account = link_account(actor=owner, provider="gway-remote", subject=stable)
    locator = {"execution_id": first["execution_id"]}
    before = list(ExternalAccount.objects.values())
    observations = list(ExecutionObservation.objects.values())
    # The gateway verifies separate credentials and supplies the same stable ID.
    # The receiver deliberately has no credential-specific rotation contract.
    for scope in ("read", "execute", "read"):
        result = invoke(principal=stable, scope=scope,
                        name="arthexis_observation_plan", arguments=locator)
        assert result["plan"]["task_id"] == doc["task_id"]
        assert result["plan"]["expected_tail"] == first["digest"]
    assert list(ExternalAccount.objects.values()) == before
    assert list(ExecutionObservation.objects.values()) == observations
    assert OwnerState.objects.get(pk=1).epoch == account.owner_epoch


def test_delivery_hints_reuse_outbox_and_do_not_grant_authority(pilot, django_user_model, monkeypatch):
    from apps.events.models import EventEnvelope
    from apps.events.services import publish
    from apps.workflows import observation_refresh as refresh

    owner, instance, doc = pilot
    first = record(pilot)
    execution_id = first["execution_id"]
    event = EventEnvelope.objects.get(event_type="workflow.external.observed",
                                      payload__execution_id=execution_id)
    hint = {"execution_id": execution_id, "expected_tail": first["digest"]}
    assert refresh.event_hint(actor=owner, event_id=event.event_id) == hint
    assert refresh.due_hints(actor=owner) == {"hints": [hint], "next_cursor": None}
    page = refresh.due_hints(actor=owner, limit=1)
    assert page == {"hints": [hint], "next_cursor": execution_id}
    assert refresh.due_hints(actor=owner, after_id=page["next_cursor"], limit=1) == {
        "hints": [], "next_cursor": None}
    other = django_user_model.objects.create_superuser(username="delivery-other")
    with pytest.raises(PermissionDenied):
        refresh.event_hint(actor=other, event_id=event.event_id)
    with pytest.raises(PermissionDenied):
        refresh.due_hints(actor=other)
    for bad in ({"limit": 0}, {"limit": 5}, {"after_id": True}, {"after_id": -1}):
        with pytest.raises(ValueError):
            refresh.due_hints(actor=owner, **bad)
    for event_type, producer, payload in (
        ("workflow.external.observed", "unknown", event.payload),
        ("unrelated", "workflows", event.payload),
        ("workflow.external.observed", "workflows", event.payload | {"principal": "a"*24}),
        ("workflow.external.observed", "workflows", event.payload | {"instance_id": instance+1}),
        ("workflow.external.observed", "workflows", event.payload | {"sequence": True}),
    ):
        forged = publish(event_type=event_type, producer=producer, payload=payload)
        assert refresh.event_hint(actor=owner, event_id=forged.event_id) is None
    now = timezone.now()
    monkeypatch.setattr(timezone, "now", lambda: now)
    second = record(pilot, doc | {"captured_at": stamp(now)})
    assert refresh.event_hint(actor=owner, event_id=event.event_id) is None
    assert refresh.due_hints(actor=owner)["hints"] == []
    now += timedelta(seconds=61)
    assert refresh.due_hints(actor=owner)["hints"] == [
        {"execution_id": execution_id, "expected_tail": second["digest"]}]
    assert ExecutionObservation.objects.count() == 2
    assert not ActionIntent.objects.exists() and not Execution.objects.exists()


def test_terminal_delivery_hint_stops_without_mutating_history(pilot):
    import hashlib
    import json

    from apps.events.models import EventEnvelope
    from apps.workflows import observation_refresh as refresh

    owner, _, doc = pilot
    first = record(pilot)
    execution_id = first["execution_id"]
    plan = refresh.candidate(actor=owner, execution_id=execution_id)
    proof = dict(task_id=doc["task_id"], repository=doc["repository"],
                 state="failed", workspace_digest="f"*64, request_digest="1"*64,
                 cleanup_verified=True, error="compute_exit_nonzero", exit_code=1)
    now = timezone.now()
    receipt = dict(request_id="f"*32, node=doc["node"], task_id=doc["task_id"],
                   repository=doc["repository"], captured_at=stamp(now), availability="observed",
                   status=dict(operation="compute", task_id=doc["task_id"],
                               compute_repository=doc["repository"], state="failed", stage="failed",
                               updated_at=(now-timedelta(seconds=1)).timestamp(),
                               compute_workspace="f"*64, error="compute_exit_nonzero",
                               compute_receipt=proof, compute_receipt_sha256=hashlib.sha256(
                                   json.dumps(proof, sort_keys=True).encode()).hexdigest()))
    refresh.accept_gateway_receipt(actor=owner, execution_id=execution_id,
                                   expected_tail=plan["expected_tail"], receipt=receipt)
    prior = list(ExecutionObservation.objects.order_by("pk").values())
    for event in EventEnvelope.objects.filter(event_type="workflow.external.observed",
                                              payload__execution_id=execution_id):
        assert refresh.event_hint(actor=owner, event_id=event.event_id) is None
    assert refresh.due_hints(actor=owner)["hints"] == []
    assert list(ExecutionObservation.objects.order_by("pk").values()) == prior


def test_collector_policy_preserves_history_and_requires_current_association(pilot):
    import hashlib
    import json

    from apps.governance.models import GovernanceEvent, OwnerState
    from apps.governance.services import link_account, revoke_account
    from apps.workflows import observation_refresh as refresh

    owner, instance, doc = pilot
    first = record(pilot)
    execution_id = first["execution_id"]
    hint = {"execution_id": execution_id, "expected_tail": first["digest"]}
    epoch = OwnerState.objects.get(pk=1).epoch
    with pytest.raises(PermissionDenied):
        refresh.collector_page(actor=owner, owner_epoch=epoch, after_id=0)
    account = link_account(actor=owner, provider="gway-remote", subject="a"*24)
    assert refresh.collector_page(actor=owner, owner_epoch=epoch, after_id=0)["hints"] == [hint]
    with pytest.raises(PermissionDenied):
        refresh.collector_plan(actor=owner, owner_epoch=epoch+1, hint=hint)
    admitted = refresh.collector_plan(actor=owner, owner_epoch=epoch, hint=hint)
    assert admitted["plan"]["task_id"] == doc["task_id"]
    assert admitted["association"] == {"id": account.pk, "version": account.version}
    assert refresh.collector_plan(actor=owner, owner_epoch=epoch,
                                  hint=hint | {"expected_tail": "0"*64})["plan"] is None
    now = timezone.now()
    proof = dict(task_id=doc["task_id"], repository=doc["repository"],
                 state="failed", workspace_digest="f"*64, request_digest="1"*64,
                 cleanup_verified=True, error="compute_exit_nonzero", exit_code=1)
    receipt = dict(request_id="e"*32, node=doc["node"], task_id=doc["task_id"],
                   repository=doc["repository"], captured_at=stamp(now), availability="observed",
                   status=dict(operation="compute", task_id=doc["task_id"],
                               compute_repository=doc["repository"], state="failed", stage="failed",
                               updated_at=(now-timedelta(seconds=1)).timestamp(),
                               compute_workspace="f"*64, error="compute_exit_nonzero",
                               compute_receipt=proof, compute_receipt_sha256=hashlib.sha256(
                                   json.dumps(proof, sort_keys=True).encode()).hexdigest()))
    kw = dict(actor=owner, owner_epoch=epoch, association=admitted["association"], **hint, receipt=receipt)
    before = list(ExecutionObservation.objects.values())
    with pytest.raises(PermissionDenied):
        refresh.accept_collector_receipt(**(kw | {"association": {"id": account.pk, "version": 2}}))
    with pytest.raises(ConfigurationError):
        refresh.accept_collector_receipt(**(kw | {"receipt": receipt | {"task_id": "b"*32}}))
    assert list(ExecutionObservation.objects.values()) == before
    saved = refresh.accept_collector_receipt(**kw)
    assert saved["sequence"] == 2 and refresh.accept_collector_receipt(**kw)["replayed"]
    task = monitor.snapshot(actor=owner, instance_id=instance)["external_executions"][0]
    assert task["provenance"] == external.COLLECTOR_PROVENANCE
    assert task["last_observed"]["receipt_sha256"] == receipt["status"]["compute_receipt_sha256"]
    assert task["history"][-1]["digest"] == first["digest"]
    assert refresh.collector_page(actor=owner, owner_epoch=epoch, after_id=0)["hints"] == []
    assert refresh.candidate(actor=owner, execution_id=execution_id) is None
    assert GovernanceEvent.objects.filter(operation="workflow.external.collect", origin="local_operator",
                                         resource=f"external-execution:{execution_id}").exists()
    with pytest.raises(ConfigurationError):
        external.preview(**args(pilot, task["last_observed"]))
    revoke_account(actor=owner, account_id=account.pk, expected_version=account.version)
    with pytest.raises(PermissionDenied):
        refresh.accept_collector_receipt(**kw)
    assert ExecutionObservation.objects.count() == 2
    assert not ActionIntent.objects.exists() and not Execution.objects.exists()


def test_collector_command_fences_os_and_owner_context(pilot, monkeypatch):
    import io
    import json

    from django.core.management import call_command
    from django.core.management.base import CommandError

    from apps.governance.models import OwnerState
    from apps.governance.services import link_account
    from apps.workflows.management.commands import observation_collect

    owner, _, _ = pilot
    first = record(pilot)
    epoch = OwnerState.objects.get(pk=1).epoch
    link_account(actor=owner, provider="gway-remote", subject="a"*24)
    flags = dict(owner_id=owner.pk, owner_epoch=epoch, confirm_local_operator=True)
    monkeypatch.setattr(observation_collect, "_local_boundary", lambda: False)
    with pytest.raises(CommandError):
        call_command("observation_collect", "pending", **flags)
    monkeypatch.setattr(observation_collect, "_local_boundary", lambda: True)
    for denied in (flags | {"owner_epoch": epoch+1}, flags | {"confirm_local_operator": False},
                   flags | {"owner_id": owner.pk+1}):
        with pytest.raises(CommandError):
            call_command("observation_collect", "pending", **denied)
    out = io.StringIO()
    call_command("observation_collect", "pending", stdout=out, **flags)
    hint = json.loads(out.getvalue())["hints"][0]
    assert hint == {"execution_id": first["execution_id"], "expected_tail": first["digest"]}
    monkeypatch.setattr(observation_collect.sys, "stdin", io.StringIO(json.dumps(hint)))
    out = io.StringIO()
    call_command("observation_collect", "plan", stdout=out, **flags)
    assert json.loads(out.getvalue())["plan"]["operation"] == "agentops.task_status"
    for invalid in ('{"execution_id":1,"execution_id":1}', '{"principal":"forged"}',
                    '{"receipt":NaN}', " " * 18000):
        monkeypatch.setattr(observation_collect.sys, "stdin", io.StringIO(invalid))
        with pytest.raises(CommandError):
            call_command("observation_collect", "plan", **flags)
    assert ExecutionObservation.objects.count() == 1
