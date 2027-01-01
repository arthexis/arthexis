"""Race independent SQLite connections at the revocation boundary."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path


def test_revocation_serializes_with_local_mutation(tmp_path):
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "arthexis.settings",
        "ARTHEXIS_DATA_DIR": str(tmp_path),
        "ARTHEXIS_DATABASE_PATH": str(tmp_path / "governance.sqlite3"),
    }
    script = textwrap.dedent("""
        import django
        django.setup()
        from concurrent.futures import ThreadPoolExecutor
        from datetime import timedelta
        from threading import Barrier
        from django.contrib.auth import get_user_model
        from django.core.exceptions import PermissionDenied
        from django.core.management import call_command
        from django.db import connections
        from django.utils import timezone
        from apps.configuration.services import (
            create_definition, review_draft, publish_draft, create_record, update_record,
        )
        from apps.configuration.models import Record
        from apps.governance.models import GovernanceEvent
        from apps.governance.services import bootstrap_owner, grant_task, revoke_task

        call_command("migrate", verbosity=0, interactive=False)
        User = get_user_model()
        owner = User.objects.create_superuser(username="owner")
        delegate = User.objects.create_user(username="delegate")
        bootstrap_owner(actor=owner)
        doc = {"schema_version": 1, "kind": "record", "fields": [
            {"id": "name", "type": "string"},
        ]}
        draft = create_definition(key="race", document=doc, actor=owner)
        draft = review_draft(definition_id=draft.pk, expected_version=1, actor=owner)
        rev = publish_draft(
            definition_id=draft.pk, expected_version=draft.version, actor=owner,
        )
        rec = create_record(revision_id=rev.pk, values={"name": "old"}, relations={}, actor=owner)
        grant = grant_task(
            actor=owner, recipient_id=delegate.pk, task="race",
            capabilities=[{"operation": "configuration.record.update", "resource": f"record:{rec.pk}"}],
            expires_at=timezone.now() + timedelta(hours=1),
        )
        barrier = Barrier(2)

        def mutate():
            try:
                actor = User.objects.get(pk=delegate.pk)
                barrier.wait(timeout=10)
                update_record(
                    actor=actor, record_id=rec.pk, expected_version=1,
                    values={"name": "new"}, relations={}, delegation_id=grant.pk, task=grant.task,
                )
                return "committed"
            except PermissionDenied:
                return "denied"
            finally:
                connections.close_all()

        def revoke():
            try:
                actor = User.objects.get(pk=owner.pk)
                barrier.wait(timeout=10)
                revoke_task(actor=actor, delegation_id=grant.pk, expected_version=1)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            mutation = pool.submit(mutate)
            revocation = pool.submit(revoke)
            result = mutation.result(timeout=20)
            revocation.result(timeout=20)

        record = Record.objects.get(pk=rec.pk)
        revoke_event = GovernanceEvent.objects.get(operation="delegation.revoke")
        updates = GovernanceEvent.objects.filter(operation="configuration.record.update")
        if result == "committed":
            assert record.version == 2 and record.values == {"name": "new"}
            assert updates.get().pk < revoke_event.pk
        else:
            assert record.version == 1 and record.values == {"name": "old"}
            assert not updates.exists()
        try:
            update_record(
                actor=delegate, record_id=rec.pk, expected_version=record.version,
                values={"name": "denied"}, relations={}, delegation_id=grant.pk, task=grant.task,
            )
        except PermissionDenied:
            pass
        else:
            raise AssertionError("revoked grant admitted a new mutation")
        connections.close_all()
    """)
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[3],
        env=env, capture_output=True, text=True, timeout=90,
    )
    assert result.returncode == 0, result.stdout + result.stderr
