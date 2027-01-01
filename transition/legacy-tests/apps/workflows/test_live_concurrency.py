"""File-backed SQLite correlated join race; only one settlement can commit."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path


def test_competing_group_settlements(tmp_path):
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "arthexis.settings",
           "ARTHEXIS_DATA_DIR": str(tmp_path),
           "ARTHEXIS_DATABASE_PATH": str(tmp_path / "live.sqlite3")}
    script = textwrap.dedent("""
        import django
        django.setup()
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from django.db import connections
        from apps.configuration.codec import ConfigurationError
        from apps.governance.services import GovernanceConflict
        from apps.workflows import live
        from apps.workflows.models import GroupSettlement
        from tests.apps.workflows.test_services import setup
        from tests.apps.workflows.test_live import _start, _command, _children, _finish, _command_args
        call_command("migrate", verbosity=0, interactive=False)
        owner, parent = _start(setup.__wrapped__(get_user_model()))
        _command(owner, parent, "open")
        for child in _children(parent).values():
            _finish(owner, child)
        first, second = [_command_args(owner, parent, "settle") for _ in range(2)]
        barrier = Barrier(2)
        def compete(args):
            try:
                barrier.wait(timeout=10)
                live.command(**args)
                return "committed"
            except (ConfigurationError, GovernanceConflict):
                return "conflict"
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(compete, (first, second)))
        assert sorted(results) == ["committed", "conflict"], results
        assert GroupSettlement.objects.count() == 1
        connections.close_all()
    """)
    result = subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).resolve().parents[3],
                            env=env, capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr
