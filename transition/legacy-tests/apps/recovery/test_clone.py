"""Rehearse export and restore in two independent disposable SQLite databases."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path


def test_offline_clone_recovery(tmp_path):
    common = {**os.environ, "DJANGO_SETTINGS_MODULE": "arthexis.settings",
              "ARTHEXIS_ARCHIVE_TEST_PATH": str(tmp_path / "archive.json")}
    prepare = """
        import django
        django.setup()
        import os
        from pathlib import Path
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from apps.configuration.codec import canonical_json
        from apps.governance.services import bootstrap_owner
        from apps.recovery import services
        from tests.apps.recovery.test_releases import _new_artifacts, _proposal, _approve, _accept
        from tests.apps.workflows.test_designer import _graph, _publish
        from apps.workflows.models import WorkflowDefinition
        call_command("migrate", verbosity=0, interactive=False)
        owner = get_user_model().objects.create_superuser(username="source")
        bootstrap_owner(actor=owner)
        services.bootstrap_locally(owner_id=owner.pk)
        _, child = _new_artifacts(owner)
        _publish(owner, _graph(child))
        proposal, view = _proposal(owner)
        _approve(owner, proposal)
        _accept(owner, proposal, view)
        WorkflowDefinition.objects.filter(pk=child.definition_id).update(draft={"invalid": True})
        archive = services.export(actor=owner)
        path = Path(os.environ["ARTHEXIS_ARCHIVE_TEST_PATH"])
        path.write_text(canonical_json(archive), encoding="utf-8")
        path.with_suffix(".sha").write_text(archive["digest"], encoding="ascii")
    """
    restore = """
        import django
        django.setup()
        import os
        import socket
        from pathlib import Path
        from unittest.mock import patch
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from apps.configuration.codec import ConfigurationError, loads
        from apps.configuration.models import Revision, Record
        from apps.governance.models import OwnerState, ExternalAccount
        from apps.governance.services import bootstrap_owner
        from apps.recovery import services
        from apps.recovery.models import RecoveryState
        from apps.recovery.restore import restore_locally
        from apps.workflows.models import ActionIntent, WorkflowRevision, WorkflowInstance
        call_command("migrate", verbosity=0, interactive=False)
        owner = get_user_model().objects.create_superuser(username="destination")
        bootstrap_owner(actor=owner)
        path = Path(os.environ["ARTHEXIS_ARCHIVE_TEST_PATH"])
        content = path.read_text(encoding="utf-8")
        fingerprint = path.with_suffix(".sha").read_text(encoding="ascii")
        def denied(*args, **kwargs):
            raise OSError("external service unavailable")
        with patch.object(socket, "create_connection", denied):
            try:
                restore_locally(owner_id=owner.pk, document=content, expected_digest="0"*64,
                                confirm_disposable_clone=True)
                raise AssertionError("wrong digest accepted")
            except ConfigurationError:
                pass
            assert Revision.objects.count() == 0
            row = restore_locally(owner_id=owner.pk, document=content, expected_digest=fingerprint,
                                  confirm_disposable_clone=True)
            assert row.digest == loads(content)["source"]["release_digest"]
            assert str(OwnerState.objects.get().context_namespace) != loads(content)["source"]["namespace"]
            assert WorkflowRevision.objects.filter(graph__schema_version=2).exists()
            assert not Record.objects.exists() and not WorkflowInstance.objects.exists()
            assert not ActionIntent.objects.exists() and not ExternalAccount.objects.exists()
            state = RecoveryState.objects.get()
            assert state.mode == "restored" and services.diagnostics_locally()["release_valid"]
            try:
                services.resume(actor=owner, expected_version=state.version, expected_digest=row.digest)
                raise AssertionError("restored clone enabled")
            except ConfigurationError:
                pass
            try:
                restore_locally(owner_id=owner.pk, document=content, expected_digest=fingerprint,
                                confirm_disposable_clone=True)
                raise AssertionError("nonempty clone overwritten")
            except ConfigurationError:
                pass
    """
    for name, script in (("source", prepare), ("destination", restore)):
        directory = tmp_path / name
        directory.mkdir()
        env = {**common, "ARTHEXIS_DATA_DIR": str(directory),
               "ARTHEXIS_DATABASE_PATH": str(directory / "db.sqlite3")}
        result = subprocess.run([sys.executable, "-c", textwrap.dedent(script)],
                                cwd=Path(__file__).resolve().parents[3], env=env,
                                capture_output=True, text=True, timeout=90)
        assert result.returncode == 0, result.stdout + result.stderr
