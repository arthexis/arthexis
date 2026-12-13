"""Cross-generation normalized fixture rehearsal on two independent SQLite DBs."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path


def test_generation_rehearsal(tmp_path):
    common = {**os.environ, "DJANGO_SETTINGS_MODULE": "arthexis.settings",
              "ARTHEXIS_GENERATION_FIXTURE": str(tmp_path / "generation-1.sqlite3")}
    source = """
        import django
        django.setup()
        import os
        import sqlite3
        from pathlib import Path
        from uuid import uuid4
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from apps.configuration.codec import canonical_json
        from apps.governance.services import bootstrap_owner
        from apps.recovery import services
        from arthexis.reconciliation.generation import EXTENDED_TABLES, _hash, inspect
        from tests.apps.recovery.test_releases import _new_artifacts, _proposal, _approve, _accept

        call_command("migrate", verbosity=0, interactive=False)
        owner = get_user_model().objects.create_superuser(username="source")
        bootstrap_owner(actor=owner)
        services.bootstrap_locally(owner_id=owner.pk)
        schema, workflow = _new_artifacts(owner)
        proposal, view = _proposal(owner)
        _approve(owner, proposal)
        _accept(owner, proposal, view)
        archive = services.export(actor=owner)
        path = Path(os.environ["ARTHEXIS_GENERATION_FIXTURE"])
        with sqlite3.connect(path) as db:
            for table, fields in EXTENDED_TABLES.items():
                db.execute("CREATE TABLE " + table + " (" + ",".join(
                    name + (" INTEGER PRIMARY KEY" if name == "id" else " INTEGER" if name == "generation" else " TEXT")
                    for name in fields) + ")")
            db.execute("INSERT INTO base_schemageneration VALUES (1)")
            db.execute("INSERT INTO migration_archive VALUES (?)", (canonical_json(archive),))
            records = {
                "record": [(41, {"revision": schema.pk, "version": 3, "values": {"private": "fixture-value"}, "relations": {}})],
                "workflow": [(51, {"revision": workflow.pk, "record": 41, "version": 1, "step": "wait", "status": "active"})],
                "transition": [(61, {"workflow": 51, "sequence": 1, "source": "", "target": "wait",
                                      "outcome": "start", "status": "active", "subject_version": 2,
                                      "command_id": str(uuid4())})],
                "execution": [(71, {"workflow": 51, "occurrence": 1, "invocation_id": str(uuid4()), "state": "uncertain"})],
                "external": [(81, {"provider": "github-fixture-v1", "repository_id": 100, "issue_id": 200, "record": 41})],
            }
            stamp = "2026-01-01T00:00:00Z"
            records["tariff"] = [(11, {"code": "legacy-tariff", "price_mxn_per_kwh": "3.0000", "active": True})]
            records["account"] = [(12, {"key": "legacy-account", "name": "Legacy account", "tariff_id": 11, "user_id": 55, "balance_kwh": "1.0000", "active": True, "created_at": stamp})]
            records["ledger"] = [(13, {"account_id": 12, "delta_kwh": "1.0000", "amount_mxn": None, "source": "legacy", "external_reference": "legacy-13", "occurred_at": stamp})]
            records["card"] = [(14, {"account_id": 12, "user_id": 55, "active": True, "auto_learned": False, "created_at": stamp})]
            records["authorization"] = [(15, {"card_id": 14, "accepted": False, "occurred_at": stamp})]
            records["ocpp"] = [(1, {"kind": "station", "id": 10, "data": {"vendor": "Fixture", "family": "", "model": "Legacy", "preferred_protocol": "ocpp1.6"}}),
                (2, {"kind": "charger", "id": 20, "data": {"identity": "legacy-fixture", "station_model": 10, "node": None, "active": True}}),
                (3, {"kind": "connector", "id": 30, "data": {"charger": 20, "number": 1, "status": "available"}}),
                (4, {"kind": "session", "id": 40, "data": {"charger": 20, "connector": 30, "remote_id": "legacy-session", "account": 12,
                    "started_at": stamp, "stopped_at": None, "last_activity_at": stamp, "historical": False,
                    "recovery_state": "unresolved", "meter_start": "0.0000", "meter_stop": None, "energy_kwh": None,
                    "meter_evidence_revision": 0, "energy_derived_revision": 0, "recovery_cleared_at": None, "recovery_clear_reason": ""}}),
                (5, {"kind": "meter", "id": 50, "data": {"transaction": 40, "sampled_at": stamp, "value": "0.0000",
                    "measurand": "Energy.Active.Import.Register", "unit": "Wh", "multiplier": 0, "source_fingerprint": ""}})]
            for kind, rows in records.items():
                db.executemany("INSERT INTO migration_" + kind + " VALUES (?,?)",
                               [(pk, canonical_json(row)) for pk, row in rows])
        fingerprint = _hash(path)
        report, _, _ = inspect(path, fingerprint)
        assert report["counts"]["record"] == 1 and report["uncertain_references"] == 1
        assert report["counts"]["ocpp"] == 5 and report["mapping"] == "normalized-fixture-1-to-2-v5"
        assert _hash(path) == fingerprint
        path.with_suffix(".sha").write_text(fingerprint, encoding="ascii")
    """
    destination = """
        import django
        django.setup()
        import os
        import shutil
        import sqlite3
        from pathlib import Path
        from unittest.mock import patch
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from apps.configuration.codec import ConfigurationError, digest
        from apps.configuration.models import Record, Revision
        from apps.governance.services import bootstrap_owner
        from apps.recovery import generation as target, services
        from apps.recovery.models import GenerationImport, HistoricalReference, RecoveryState
        from apps.workflows.models import ActionIntent, WorkflowInstance
        from apps.ocpp.models import Charger, OcppTransaction, MeterValue
        from apps.energy.models import CustomerAccount, LedgerEntry
        from apps.cards.models import CardCredential
        from arthexis.reconciliation.generation import _hash, inspect

        call_command("migrate", verbosity=0, interactive=False)
        owner = get_user_model().objects.create_superuser(username="destination")
        bootstrap_owner(actor=owner)
        path = Path(os.environ["ARTHEXIS_GENERATION_FIXTURE"])
        fingerprint = path.with_suffix(".sha").read_text(encoding="ascii")
        report, _, _ = inspect(path, fingerprint)
        args = dict(owner_id=owner.pk, source=path, expected_sha256=fingerprint,
                    expected_plan_digest=digest(report), confirm_disposable_clone=True)
        def reject(fn):
            try:
                fn()
            except ConfigurationError:
                return
            raise AssertionError("Invalid generation operation accepted")
        reject(lambda: target.apply_locally(**{**args, "expected_plan_digest": "0"*64}))
        reject(lambda: target.apply_locally(**{**args, "confirm_disposable_clone": False}))
        assert not Revision.objects.exists()
        # Inject an error after native restore and before migration receipt.
        with patch.object(target, "publish", side_effect=RuntimeError("outbox unavailable")):
            try:
                target.apply_locally(**args)
            except RuntimeError:
                pass
            else:
                raise AssertionError("Failed publication accepted")
        assert not Revision.objects.exists() and not RecoveryState.objects.exists()
        assert not Charger.objects.exists()
        row = target.apply_locally(**args)
        assert target.apply_locally(**args).pk == row.pk
        assert GenerationImport.objects.count() == 1
        assert Record.objects.get(pk=41).version == 3
        assert HistoricalReference.objects.get(kind="execution").document["state"] == "uncertain"
        assert not WorkflowInstance.objects.exists() and not ActionIntent.objects.exists()
        assert RecoveryState.objects.get().mode == "restored"
        from django.apps import apps
        assert not any(model.objects.exists() for model in apps.get_app_config("ocpp").get_models())
        session = HistoricalReference.objects.get(kind="ocpp", source_id=4).document["data"]
        meter = HistoricalReference.objects.get(kind="ocpp", source_id=5).document["data"]
        assert session["recovery_state"] == "unresolved" and session["meter_stop"] is None
        assert meter["transaction"] == 40 and meter["value"] == "0.0000"
        assert session["account"] == 12 and "id_tag" not in session
        assert not CustomerAccount.objects.get(pk=12).active and LedgerEntry.objects.get(pk=13).amount_mxn is None
        assert HistoricalReference.objects.get(kind="card", source_id=14).document["account_id"] == 12
        assert not CardCredential.objects.exists()
        reject(lambda: services.require_dispatch())
        assert _hash(path) == fingerprint
        # Unsupported source table and OCPP data block instead of disappearing.
        bad = path.with_name("bad.sqlite3")
        shutil.copyfile(path, bad)
        with sqlite3.connect(bad) as db:
            db.execute("INSERT INTO migration_ocpp VALUES (999, '{}')")
        reject(lambda: inspect(bad, _hash(bad)))
        with sqlite3.connect(bad) as db:
            db.execute("DELETE FROM migration_ocpp WHERE id=999")
            db.execute("CREATE TABLE unrecognized (id INTEGER)")
        reject(lambda: inspect(bad, _hash(bad)))
        # Idempotent resume is evidence-bound, not a second import or overwrite.
        Record.objects.filter(pk=41).update(version=4)
        reject(lambda: target.apply_locally(**args))
        assert GenerationImport.objects.count() == 1
        assert _hash(path) == fingerprint
    """
    # Recreate an accepted v3 receipt in a disposable target and verify
    # both old-plan reconciliation and rejection of a replacement v5 plan.
    legacy = destination.split('        reject(lambda: target.apply_locally')[0] + """
        from arthexis.reconciliation import generation
        with patch.object(generation, "EXTENDED_MAPPING", generation.LEGACY_EXTENDED_MAPPING):
            old_report, _, _ = inspect(path, fingerprint)
            old_args = {**args, "expected_plan_digest": digest(old_report)}
            prior = target.apply_locally(**old_args)
        assert OcppTransaction.objects.count() == 1
        assert target.apply_locally(**old_args).pk == prior.pk
        reject(lambda: target.apply_locally(**args))
        prior.refresh_from_db()
        assert prior.report == old_report
        assert prior.plan_digest == digest(old_report)
    """
    for name, script in (("source", source), ("destination", destination), ("legacy", legacy)):
        directory = tmp_path / name
        directory.mkdir()
        env = {**common, "ARTHEXIS_DATA_DIR": str(directory),
               "ARTHEXIS_DATABASE_PATH": str(directory / "db.sqlite3")}
        result = subprocess.run([sys.executable, "-c", textwrap.dedent(script)],
                                cwd=Path(__file__).resolve().parents[3], env=env,
                                capture_output=True, text=True, timeout=90)
        assert result.returncode == 0, result.stdout + result.stderr
