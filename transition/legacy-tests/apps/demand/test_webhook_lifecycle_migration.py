"""Preserve webhook history without inventing reconciliation evidence."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

pytestmark = pytest.mark.migration


def test_webhook_evidence_upgrade_and_rollback(tmp_path):
    script = textwrap.dedent("""
        import django
        django.setup()
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        from django.utils import timezone
        from uuid import uuid4

        old = ("demand", "0027_github_webhook_lifecycle")
        middle = ("demand", "0028_webhook_delivery_evidence")
        new = ("demand", "0029_webhook_reconciliation_evidence")
        def step(target):
            executor = MigrationExecutor(connection)
            executor.migrate([target])
            return executor.loader.project_state([target]).apps

        apps = step(old)
        repo = apps.get_model("demand", "Repository").objects.create(
            provider="github-inventory-v1", external_id=101,
            name="arthexis/disposable", status="inventory-only")
        enrollment = apps.get_model("demand", "GitHubWebhookEnrollment").objects.create(
            repository=repo, owner_epoch=1)
        hint = apps.get_model("demand", "GitHubRefreshHint").objects.create(
            enrollment=enrollment, delivery_id=uuid4(), kind="issue", external_id=501,
            number=1, processed_at=timezone.now())
        row = apps.get_model("demand", "GitHubWebhookLifecycle").objects.create(
            repository=repo, repository_name=repo.name, external_id=101, owner_epoch=1,
            command_id=uuid4(), action="enable", state="configured",
            code="awaiting_delivery", hook_id=9)

        apps = step(middle)
        Lifecycle = apps.get_model("demand", "GitHubWebhookLifecycle")
        assert Lifecycle.objects.filter(pk=row.pk, verified_at__isnull=True,
                                        verified_delivery__isnull=True).exists()
        Lifecycle.objects.filter(pk=row.pk).update(
            verified_at=timezone.now(), verified_delivery=hint.delivery_id)
        apps = step(new)
        Hint = apps.get_model("demand", "GitHubRefreshHint")
        assert Hint.objects.filter(pk=hint.pk, processed_at__isnull=False,
                                   reconciled_at__isnull=True).exists()
        assert apps.get_model("demand", "GitHubWebhookLifecycle").objects.filter(
            pk=row.pk, verified_delivery=hint.delivery_id).exists()
        Hint.objects.filter(pk=hint.pk).update(reconciled_at=timezone.now())

        apps = step(middle)
        assert apps.get_model("demand", "GitHubRefreshHint").objects.filter(
            pk=hint.pk, processed_at__isnull=False).exists()
        assert apps.get_model("demand", "GitHubWebhookLifecycle").objects.filter(
            pk=row.pk, verified_delivery=hint.delivery_id).exists()
        apps = step(old)
        assert apps.get_model("demand", "GitHubWebhookLifecycle").objects.filter(
            pk=row.pk, hook_id=9).exists()
        apps = step(new)
        assert apps.get_model("demand", "GitHubWebhookLifecycle").objects.filter(
            pk=row.pk, hook_id=9, verified_delivery__isnull=True).exists()
        assert apps.get_model("demand", "GitHubRefreshHint").objects.filter(
            pk=hint.pk, processed_at__isnull=False, reconciled_at__isnull=True).exists()
        assert apps.get_model("demand", "GitHubWebhookEnrollment").objects.filter(
            pk=enrollment.pk, active=True).exists()
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA foreign_key_check")
            assert cursor.fetchall() == []
            cursor.execute("PRAGMA integrity_check")
            assert cursor.fetchall() == [("ok",)]
    """)
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "arthexis.settings",
           "ARTHEXIS_DATA_DIR": str(tmp_path),
           "ARTHEXIS_DATABASE_PATH": str(tmp_path / "webhook.sqlite3")}
    result = subprocess.run([sys.executable, "-c", script],
                            cwd=Path(__file__).resolve().parents[3], env=env,
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
