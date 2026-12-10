"""Race independent fixture admission calls against a file-backed SQLite DB."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path


def test_provider_capacity_contention(tmp_path):
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "arthexis.settings",
           "ARTHEXIS_DATA_DIR": str(tmp_path),
           "ARTHEXIS_DATABASE_PATH": str(tmp_path / "dispatch.sqlite3")}
    script = textwrap.dedent("""
        import django
        django.setup()
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from django.db import connections
        from apps.workflows import dispatch_provider, executions
        from apps.workflows.models import ActionIntent, DispatchFixtureJob
        from tests.apps.workflows.test_dispatch import setup, _work, _queued, _claim, _stamp

        call_command("migrate", verbosity=0, interactive=False)
        fixture = setup.__wrapped__(get_user_model())
        owner = fixture[0]
        admitted = []
        for offset in (0, 1):
            queued, _ = _queued(_work(fixture), stamp=_stamp(offset))
            claimed = _claim(owner, queued)
            result = executions._begin_dispatch(
                actor=owner, execution_id=claimed.pk, expected_version=claimed.version,
                fence=claimed.fence,
            )
            admitted.append((result.intent_id, result.fence))
        barrier = Barrier(2)
        def submit(args):
            try:
                intent_id, fence = args
                intent = ActionIntent.objects.get(pk=intent_id)
                barrier.wait(timeout=10)
                return dispatch_provider.execute(intent, fence).reason
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, admitted))
        assert sorted(results) == ["admitted", "provider-capacity"], results
        assert DispatchFixtureJob.objects.filter(admitted=True).count() == 1
        assert DispatchFixtureJob.objects.count() == 2
        connections.close_all()
    """)
    result = subprocess.run([sys.executable, "-c", script],
                            cwd=Path(__file__).resolve().parents[3], env=env,
                            capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr
