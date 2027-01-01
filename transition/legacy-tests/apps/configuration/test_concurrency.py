"""Use independent connections against a disposable file-backed SQLite DB."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path


def test_concurrent_draft_writers_have_one_winner(tmp_path):
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "arthexis.settings",
        "ARTHEXIS_DATA_DIR": str(tmp_path),
        "ARTHEXIS_DATABASE_PATH": str(tmp_path / "configuration.sqlite3"),
    }
    script = textwrap.dedent("""
        import django
        django.setup()
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from django.db import connections
        from apps.configuration.services import (
            ConfigurationConflict, create_definition, save_draft,
        )
        from apps.configuration.models import Definition
        from apps.governance.services import bootstrap_owner

        call_command("migrate", verbosity=0, interactive=False)
        user = get_user_model().objects.create_superuser(username="owner")
        bootstrap_owner(actor=user)
        doc = {"schema_version": 1, "kind": "record", "fields": []}
        definition = create_definition(key="concurrency", document=doc, actor=user)
        barrier = Barrier(2)

        def write(label):
            try:
                actor = get_user_model().objects.get(pk=user.pk)
                barrier.wait(timeout=10)
                save_draft(
                    definition_id=definition.pk, expected_version=1,
                    document={**doc, "label": label}, actor=actor,
                )
                return "saved"
            except ConfigurationConflict:
                return "conflict"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(write, ["first", "second"]))
        assert sorted(results) == ["conflict", "saved"], results
        result = Definition.objects.get(pk=definition.pk)
        assert result.version == 2
        assert result.draft["label"] in {"first", "second"}
        connections.close_all()
    """)
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[3],
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert result.returncode == 0, result.stdout + result.stderr
