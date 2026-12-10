"""Independent SQLite connections contend for the same last business slot."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path


def test_competing_reservations_do_not_exceed_capacity(tmp_path):
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "arthexis.settings",
           "ARTHEXIS_DATA_DIR": str(tmp_path),
           "ARTHEXIS_DATABASE_PATH": str(tmp_path / "workspace.sqlite3")}
    script = textwrap.dedent("""
        import django
        django.setup()
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from uuid import uuid4
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from django.db import connections
        from apps.configuration import services as config
        from apps.demand import services as demand, workspace
        from apps.demand.models import Reservation, WorkspaceEvent
        from apps.governance.services import bootstrap_owner
        from apps.workflows import definitions, services as workflows

        call_command("migrate", verbosity=0, interactive=False)
        User = get_user_model()
        owner = User.objects.create_superuser(username="owner")
        bootstrap_owner(actor=owner)
        draft = config.create_definition(actor=owner, key="work",
            document={"schema_version": 1, "kind": "record", "fields": []})
        draft = config.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
        schema = config.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
        graph = {"schema_version": 1, "subject": {"definition": "work", "revision": 1},
                 "start": "wait", "steps": {"wait": {"kind": "wait", "edges": {"continue": {"target": "done"}}},
                 "done": {"kind": "terminal", "result": "success"}}}
        draft = definitions.create_definition(actor=owner, key="flow", graph=graph)
        draft = definitions.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
        revision = definitions.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
        workspace.set_limit(actor=owner, limit=1, expected_version=1)
        items = []
        for _ in range(2):
            record = config.create_record(actor=owner, revision_id=schema.pk, values={}, relations={})
            item = demand.create_demand(actor=owner, record_id=record.pk, kind="request")
            started = workflows.start(actor=owner, revision_id=revision.pk, subject_id=record.pk,
                                      expected_subject_version=1, command_id=uuid4())
            workspace.select_workflow(actor=owner, demand_id=item.pk, workflow_id=started.instance_id,
                                      expected_version=workspace.dashboard(actor=owner)["version"])
            items.append(item.pk)
        version = workspace.dashboard(actor=owner)["version"]
        barrier = Barrier(2)
        def submit(item):
            try:
                actor = User.objects.get(pk=owner.pk)
                barrier.wait(timeout=10)
                return workspace.reserve(actor=actor, demand_id=item, expected_version=version,
                                         command_id=uuid4()).pk
            except demand.DemandConflict:
                return None
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, items))
        assert sum(item is not None for item in results) == 1, results
        assert Reservation.objects.filter(released_at__isnull=True).count() == 1
        assert WorkspaceEvent.objects.filter(operation="reservation.acquire").count() == 1
        assert workspace.dashboard(actor=owner)["available"] == 0
        connections.close_all()
    """)
    result = subprocess.run([sys.executable, "-c", script],
                            cwd=Path(__file__).resolve().parents[3], env=env,
                            capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr
