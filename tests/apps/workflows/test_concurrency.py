"""Exercise competing approval commands on disposable file-backed SQLite."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path


def test_competing_approvals_commit_once(tmp_path):
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "arthexis.settings",
        "ARTHEXIS_DATA_DIR": str(tmp_path),
        "ARTHEXIS_DATABASE_PATH": str(tmp_path / "workflows.sqlite3"),
    }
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
        from apps.events.models import EventEnvelope
        from apps.governance.services import bootstrap_owner
        from apps.workflows import definitions, services
        from apps.workflows.definitions import WorkflowConflict
        from apps.workflows.models import Transition, WorkflowInstance

        call_command("migrate", verbosity=0, interactive=False)
        User = get_user_model()
        owner = User.objects.create_superuser(username="owner")
        bootstrap_owner(actor=owner)
        schema = config.create_definition(
            actor=owner, key="work",
            document={"schema_version": 1, "kind": "record", "fields": []},
        )
        schema = config.review_draft(actor=owner, definition_id=schema.pk, expected_version=1)
        revision = config.publish_draft(actor=owner, definition_id=schema.pk,
                                        expected_version=schema.version)
        subject = config.create_record(actor=owner, revision_id=revision.pk, values={}, relations={})
        graph = {
            "schema_version": 1, "subject": {"definition": "work", "revision": 1},
            "start": "review", "steps": {
                "review": {"kind": "decision", "edges": {"approve": {"target": "done"}}},
                "done": {"kind": "terminal", "result": "success"},
            },
        }
        draft = definitions.create_definition(actor=owner, key="race", graph=graph)
        draft = definitions.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
        workflow = definitions.publish_draft(actor=owner, definition_id=draft.pk,
                                              expected_version=draft.version)
        started = services.start(actor=owner, revision_id=workflow.pk, subject_id=subject.pk,
                                 expected_subject_version=subject.version, command_id=uuid4())
        preview = services.preview_transition(actor=owner, instance_id=started.instance_id,
                                              outcome="approve")
        barrier = Barrier(2)
        commands = [uuid4(), uuid4()]

        def submit(command_id):
            try:
                actor = User.objects.get(pk=owner.pk)
                barrier.wait(timeout=10)
                result = services.transition(
                    actor=actor, instance_id=started.instance_id, outcome="approve",
                    expected_version=preview["version"],
                    expected_subject_version=preview["subject_version"],
                    approval_digest=preview["approval_digest"], command_id=command_id,
                )
                return result.pk
            except WorkflowConflict:
                return None
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, commands))
        assert sum(result is not None for result in results) == 1, results
        winner = commands[next(i for i, result in enumerate(results) if result is not None)]
        receipt = services.transition(
            actor=owner, instance_id=started.instance_id, outcome="approve",
            expected_version=preview["version"], expected_subject_version=preview["subject_version"],
            approval_digest=preview["approval_digest"], command_id=winner,
        )
        assert receipt.sequence == 2 and receipt.status == "success"
        assert WorkflowInstance.objects.get(pk=started.instance_id).version == 2
        assert Transition.objects.count() == 2
        assert EventEnvelope.objects.filter(producer="workflows").count() == 2
        connections.close_all()
    """)
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[3],
        env=env, capture_output=True, text=True, timeout=90,
    )
    assert result.returncode == 0, result.stdout + result.stderr
