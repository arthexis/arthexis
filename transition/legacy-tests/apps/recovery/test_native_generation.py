"""Native disposable fixture extraction and independent generation rehearsal."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path


def test_native_generation_history(tmp_path):
    common = {**os.environ, "DJANGO_SETTINGS_MODULE": "arthexis.settings",
              "ARTHEXIS_NATIVE_FIXTURE": str(tmp_path / "native.sqlite3"),
              "ARTHEXIS_NORMALIZED_FIXTURE": str(tmp_path / "normalized.sqlite3")}
    source = """
        import django
        django.setup()
        import os
        import sqlite3
        import shutil
        from pathlib import Path
        from contextlib import closing
        from decimal import Decimal
        from uuid import uuid4
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from django.db import connections
        from django.utils import timezone
        from apps.configuration import services as config
        from apps.configuration.codec import ConfigurationError
        from apps.demand.models import Repository, Issue, DemandItem, IssueLink, PullRequest
        from apps.demand.models import WorkspacePolicy, WorkspaceEntry, Package, PackageLine, PackagePull
        from apps.governance.services import bootstrap_owner
        from apps.nodes.models import Node
        from apps.energy.models import EnergyTariff, CustomerAccount, LedgerEntry
        from apps.recovery import services
        from apps.recovery.models import RecoveryState
        from apps.workflows import executions
        from apps.workflows import services as workflows
        from tests.apps.recovery.test_releases import _new_artifacts, _proposal, _approve, _accept
        from tests.apps.workflows.test_designer import _graph, _publish
        from tests.apps.workflows.test_live import _command, _children
        from tests.apps.workflows.test_services import _args
        from arthexis.reconciliation.generation import _hash, inspect
        from arthexis.reconciliation.native_export import export_native

        call_command("migrate", verbosity=0, interactive=False)
        from tests.apps.recovery.legacy_card_fixture import legacy_card_models
        CardCredential, AuthorizationAttempt = legacy_card_models()
        Charger = CardCredential._meta.apps.get_model("ocpp", "Charger")
        Connector = CardCredential._meta.apps.get_model("ocpp", "Connector")
        MeterValue = CardCredential._meta.apps.get_model("ocpp", "MeterValue")
        OcppTransaction = CardCredential._meta.apps.get_model("ocpp", "OcppTransaction")
        StationModel = CardCredential._meta.apps.get_model("ocpp", "StationModel")
        OcppPolicy = CardCredential._meta.apps.get_model("ocpp", "OcppPolicy")
        ProtocolOperation = CardCredential._meta.apps.get_model("ocpp", "ProtocolOperation")
        MeterReadingBatch = CardCredential._meta.apps.get_model("ocpp", "MeterReadingBatch")
        CompatibilityEvidence = CardCredential._meta.apps.get_model("ocpp", "CompatibilityEvidence")
        ChargerTimelineProgress = CardCredential._meta.apps.get_model("ocpp", "ChargerTimelineProgress")
        ChargingProfile = CardCredential._meta.apps.get_model("ocpp", "ChargingProfile")
        Reservation = CardCredential._meta.apps.get_model("ocpp", "Reservation")
        ChargerVariable = CardCredential._meta.apps.get_model("ocpp", "ChargerVariable")
        CertificateRecord = CardCredential._meta.apps.get_model("ocpp", "CertificateRecord")
        NotificationRecord = CardCredential._meta.apps.get_model("ocpp", "NotificationRecord")
        MonitoringRecord = CardCredential._meta.apps.get_model("ocpp", "MonitoringRecord")
        OperationalStatusRecord = CardCredential._meta.apps.get_model("ocpp", "OperationalStatusRecord")
        owner = get_user_model().objects.create_superuser(username="native-source")
        bootstrap_owner(actor=owner)
        services.bootstrap_locally(owner_id=owner.pk)
        schema, child = _new_artifacts(owner)
        advanced = _publish(owner, _graph(child))
        node = Node.objects.create(identifier="fixture-node", display_name="Fixture node", role="satellite")
        draft = config.create_definition(actor=owner, key="node-metadata",
            document={"schema_version": 1, "kind": "node_extension", "fields": [{"id": "note", "type": "string"}]})
        draft = config.review_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
        extension = config.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
        record = config.create_record(actor=owner, revision_id=schema.pk, values={"private": "fixture"}, relations={})
        config.create_record(actor=owner, revision_id=extension.pk, values={"note": "historical"}, relations={}, native_node_id=node.pk)
        proposal, view = _proposal(owner)
        _approve(owner, proposal)
        release = _accept(owner, proposal, view)
        state = RecoveryState.objects.get()
        services.resume(actor=owner, expected_version=state.version, expected_digest=release.digest)
        parent = workflows.start(actor=owner, revision_id=advanced.pk, subject_id=record.pk,
                                 expected_subject_version=record.version, command_id=uuid4()).instance_id
        _command(owner, parent, "open")
        for token in _children(parent).values():
            workflows.transition(**_args(owner, token, "continue"))
        _command(owner, parent, "settle")
        _command(owner, parent, "open")
        token = _children(parent)["iteration"]
        view = executions.preview(actor=owner, instance_id=token, action="fixture.inspect", inputs={"amount": 5})
        queued = executions.queue(actor=owner, instance_id=token, action="fixture.inspect",
                                 inputs=view["inputs"], approval_digest=view["approval_digest"], command_id=uuid4())
        claimed = executions.claim(actor=owner, execution_id=queued.pk, expected_version=queued.version)
        admitted = executions._begin_dispatch(actor=owner, execution_id=claimed.pk,
                                               expected_version=claimed.version, fence=claimed.fence)
        unresolved = executions.reconcile(actor=owner, execution_id=admitted.pk, expected_version=admitted.version)
        assert unresolved.state == "uncertain"
        repo = Repository.objects.create(provider="github-fixture-v1", external_id=17, name="fixture/repo")
        issue = Issue.objects.create(provider=repo.provider, external_id=23, repository=repo, number=1,
                                     title="Fixture demand", state="open", remote_updated_at=timezone.now(),
                                     observed_at=timezone.now(), payload_digest="a"*64)
        demand = DemandItem.objects.create(record=record, kind="request")
        IssueLink.objects.create(demand=demand, issue=issue)
        pull = PullRequest.objects.create(repository=repo, external_id=29, number=2)
        WorkspacePolicy.objects.create(limit=3)
        WorkspaceEntry.objects.create(demand=demand, workflow_id=parent)
        package_record = config.create_record(actor=owner, revision_id=schema.pk, values={"private": "package"}, relations={})
        package = Package.objects.create(demand=demand, record=package_record)
        line_record = config.create_record(actor=owner, revision_id=schema.pk, values={"private": "line"}, relations={})
        line = PackageLine.objects.create(package=package, record=line_record)
        PackagePull.objects.create(line=line, pull=pull)
        station = StationModel.objects.create(vendor="Fixture", model="Model", family="Family")
        charger = Charger.objects.create(identity="fixture-charger", station_model=station, node_id=node.pk,
                                         connection_token_hash="fixture-excluded-token")
        connector = Connector.objects.create(charger=charger, number=1)
        stamp = timezone.now()
        tariff = EnergyTariff.objects.create(code="fixture-tariff", price_mxn_per_kwh=Decimal("4.2500"))
        # The session must follow its source account, never the first row or session ID.
        Account = CardCredential._meta.apps.get_model("energy", "CustomerAccount")
        Account.objects.create(pk=7, key="other-account", name="Other", tariff_id=tariff.pk)
        account = Account.objects.create(pk=41, key="fixture-account", name="Fixture account",
            tariff_id=tariff.pk, user_id=owner.pk,
            ocpp_id_tag="fixture-account-tag", balance_kwh=Decimal("5.1250"))
        LedgerEntry.objects.create(account_id=account.pk, delta_kwh=Decimal("5.1250"), amount_mxn=Decimal("21.78"),
                                   source="fixture", external_reference="ledger-1")
        LedgerEntry.objects.create(account_id=account.pk, delta_kwh=Decimal("0.0000"), amount_mxn=None, source="fixture")
        card = CardCredential.objects.create(external_id="fixture-raw-rfid", ocpp_id_tag="fixture-card-tag",
                                             label="fixture-secret-label", account_id=account.pk, user_id=owner.pk)
        AuthorizationAttempt.objects.create(card=card, presented_id="fixture-presented-id", accepted=True, reason="fixture-secret-reason")
        OcppPolicy.objects.create(pk=1, charger_admission_mode="open", protocol_mode="open", card_mode="open")
        ProtocolOperation.objects.create(charger=charger, version="ocpp1.6", direction="csms_to_charge_point",
                                         action="Reset", status="recovery_required", request_payload={"secret": "fixture-operation-payload"})
        MeterReadingBatch.objects.create(charger=charger, payload={"secret": "fixture-batch-payload"})
        CompatibilityEvidence.objects.create(charger=charger, kind="fixture", details={"secret": "fixture-compatibility-payload"})
        ChargerTimelineProgress.objects.create(charger=charger, state="historical")
        session = OcppTransaction.objects.create(charger=charger, connector=connector, remote_id="fixture-session", account_id=account.pk, id_tag="fixture-session-tag",
            started_at=stamp, stopped_at=stamp, last_activity_at=stamp, recovery_state="completed",
            meter_start=Decimal("1.0000"), meter_stop=Decimal("2.0000"), energy_kwh=Decimal("0.0010"))
        for value in ("1.0000", "2.0000"):
            MeterValue.objects.create(transaction=session, sampled_at=stamp, value=Decimal(value))
        ChargingProfile.objects.create(charger=charger, remote_id="profile-1", purpose="TxProfile", kind="Absolute", payload={"fixture": "excluded-profile-payload"})
        Reservation.objects.create(charger=charger, connector=connector, remote_id="reservation-1", id_tag="fixture-excluded-tag", expires_at=stamp)
        ChargerVariable.objects.create(charger=charger, component="fixture", variable="secret", value="fixture-excluded-value")
        CertificateRecord.objects.create(charger=charger, certificate_type="fixture", fingerprint="fixture-fingerprint")
        NotificationRecord.objects.create(charger=charger, action="fixture", payload={"fixture": "excluded-notification-payload"})
        MonitoringRecord.objects.create(charger=charger, event_type="fixture", severity=1)
        OperationalStatusRecord.objects.create(charger=charger, kind="firmware", status="fixture")
        native = Path(os.environ["ARTHEXIS_NATIVE_FIXTURE"])
        normalized = Path(os.environ["ARTHEXIS_NORMALIZED_FIXTURE"])
        db = Path(connections["default"].settings_dict["NAME"])
        connections.close_all()
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro", uri=True)) as source, closing(sqlite3.connect(native)) as target:
            source.backup(target)
        fingerprint = _hash(native)
        result = export_native(native, fingerprint, normalized, confirm_disposable_fixture=True)
        assert _hash(native) == fingerprint
        assert result["counts"]["group"] == 2 and result["counts"]["settlement"] == 1
        assert result["counts"]["extension"] == 1 and result["counts"]["ocpp"] == 13
        assert result["uncertain_references"] == 1 and result["counts"]["external"] == 1
        assert result["counts"]["domain"] == 5
        assert result["counts"]["tariff"] == 1 and result["counts"]["account"] == 2 and result["counts"]["ledger"] == 2
        assert result["counts"]["card"] == 1 and result["counts"]["authorization"] == 1 and result["counts"]["auxiliary"] == 5
        for secret in (b"fixture-excluded-token", b"fixture-excluded-tag", b"fixture-excluded-value", b"excluded-profile-payload", b"excluded-notification-payload", b"fixture-account-tag", b"fixture-card-tag", b"fixture-raw-rfid",
                       b"fixture-presented-id", b"fixture-secret-label", b"fixture-secret-reason", b"fixture-session-tag",
                       b"fixture-operation-payload", b"fixture-batch-payload", b"fixture-compatibility-payload"):
            assert secret not in normalized.read_bytes()
        assert normalized.stat().st_mode & 0o077 == 0
        report, archive, rows = inspect(normalized, result["source_sha256"])
        assert rows["source"][1]["sha256"] == fingerprint
        assert rows["attribution"] and rows["release"]
        assert report["mapping"] == "native-fixture-2-to-2-v4"
        normalized.with_suffix(".sha").write_text(result["source_sha256"], encoding="ascii")
        # A populated unsupported domain must be rejected, not silently omitted.
        bad = native.with_name("bad-native.sqlite3")
        shutil.copyfile(native, bad)
        with sqlite3.connect(bad) as modified:
            modified.execute("CREATE TABLE unsupported_native(id INTEGER)")
            modified.execute("INSERT INTO unsupported_native VALUES (1)")
        try:
            export_native(bad, _hash(bad), normalized.with_name("rejected.sqlite3"), confirm_disposable_fixture=True)
            raise AssertionError("unsupported native domain accepted")
        except ConfigurationError:
            pass
        assert not normalized.with_name("rejected.sqlite3").exists()
        changed = native.with_name("changed-schema.sqlite3")
        shutil.copyfile(native, changed)
        with sqlite3.connect(changed) as modified:
            modified.execute("ALTER TABLE energy_customeraccount ADD COLUMN unknown_data TEXT")
        try:
            export_native(changed, _hash(changed), normalized.with_name("rejected.sqlite3"), confirm_disposable_fixture=True)
            raise AssertionError("unknown retained column accepted")
        except ConfigurationError:
            pass
        assert not normalized.with_name("rejected.sqlite3").exists()
    """
    destination = """
        import django
        django.setup()
        import os
        from pathlib import Path
        from unittest.mock import patch
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from apps.configuration.codec import ConfigurationError, digest
        from copy import deepcopy
        from arthexis.reconciliation.native_generation import validate_history
        from apps.configuration.models import Record, Revision
        from apps.governance.services import bootstrap_owner
        from apps.nodes.models import Node
        from apps.energy.models import EnergyTariff, CustomerAccount, LedgerEntry
        from apps.recovery import generation, services
        from apps.recovery.models import GenerationImport, HistoricalReference, RecoveryState
        from apps.workflows.models import ActionIntent, WorkflowInstance
        from arthexis.reconciliation.generation import inspect

        call_command("migrate", verbosity=0, interactive=False)
        users = get_user_model()
        users.objects.create_user(username="unrelated-local")
        owner = users.objects.create_superuser(username="native-destination")
        bootstrap_owner(actor=owner)
        path = Path(os.environ["ARTHEXIS_NORMALIZED_FIXTURE"])
        sha = path.with_suffix(".sha").read_text(encoding="ascii")
        report, archive, rows = inspect(path, sha)
        # A dangling source FK must stop reconciliation before any target write.
        orphan = deepcopy(rows)
        session = next(row for row in orphan["ocpp"].values() if row["kind"] == "session")
        session["data"]["account"] = 999999
        try:
            validate_history(archive, orphan)
        except ConfigurationError:
            pass
        else:
            raise AssertionError("session with unknown commercial account accepted")

        # Direct normalized evidence tampering must fail before any target write.
        for kind, field, value in (("settlement", "digest", "0"*64), ("token", "instance", 999999),
                                   ("attribution", "meta", {"unexpected": "field"})):
            bad = deepcopy(rows)
            next(iter(bad[kind].values()))[field] = value
            try:
                validate_history(archive, bad)
                raise AssertionError("invalid native evidence accepted")
            except ConfigurationError:
                pass
        args = dict(owner_id=owner.pk, source=path, expected_sha256=sha,
                    expected_plan_digest=digest(report), confirm_disposable_clone=True)
        with patch.object(generation, "publish", side_effect=RuntimeError("audit unavailable")):
            try:
                generation.apply_locally(**args)
            except RuntimeError:
                pass
            else:
                raise AssertionError("failed native migration accepted")
        assert not Revision.objects.exists() and not Node.objects.exists()
        assert not CustomerAccount.objects.exists() and not LedgerEntry.objects.exists()
        row = generation.apply_locally(**args)
        assert generation.apply_locally(**args).pk == row.pk
        assert not Node.objects.get().active
        assert Record.objects.get(native_node__isnull=False).native_node_id == Node.objects.get().pk
        assert HistoricalReference.objects.filter(kind="settlement").count() == 1
        assert HistoricalReference.objects.filter(kind="domain").count() == 5
        from apps.demand.models import WorkspacePolicy, WorkspaceEntry, Package

        assert not WorkspacePolicy.objects.exists() and not WorkspaceEntry.objects.exists() and not Package.objects.exists()
        assert HistoricalReference.objects.filter(kind="execution", document__state="uncertain").count() == 1
        assert HistoricalReference.objects.filter(kind="attribution", document__actors=[1]).exists()
        assert not WorkflowInstance.objects.exists() and not ActionIntent.objects.exists()
        from django.apps import apps
        assert not list(apps.get_app_config("ocpp").get_models())
        assert HistoricalReference.objects.filter(kind="ocpp", document__kind="meter").count() == 2
        account = CustomerAccount.objects.get(key="fixture-account")
        assert account.pk == 41
        assert not LedgerEntry.objects.filter(account__key="other-account").exists()
        paid = LedgerEntry.objects.get(external_reference="ledger-1")
        assert (paid.account_id, str(paid.delta_kwh), str(paid.amount_mxn)) == (41, "5.1250", "21.78")
        assert not account.active and account.user_id is None and not account.tariff.active
        assert str(account.balance_kwh) == "5.1250" and LedgerEntry.objects.filter(account=account).count() == 2
        assert LedgerEntry.objects.filter(amount_mxn__isnull=True).count() == 1
        session = HistoricalReference.objects.get(kind="ocpp", document__kind="session").document["data"]
        assert session["account"] == account.pk and session["energy_kwh"] == "0.0010"
        assert "id_tag" not in session
        assert not list(apps.get_app_config("cards").get_models())
        assert HistoricalReference.objects.filter(kind="card", document__account_id=account.pk).count() == 1
        assert HistoricalReference.objects.filter(kind="authorization").count() == 1
        assert HistoricalReference.objects.filter(kind="ocpp").count() == 13
        assert HistoricalReference.objects.filter(kind="ocpp", document__kind="reservation").exists()
        assert RecoveryState.objects.get().mode == "restored"
        try:
            services.require_dispatch()
            raise AssertionError("restored clone enabled dispatch")
        except ConfigurationError:
            pass
        # Create a separately hashed immutable backup of the restored target.
        import sqlite3
        from contextlib import closing
        from django.db import connections
        from arthexis.reconciliation.generation import _hash
        from arthexis.reconciliation.native_export import export_native

        native = path.with_name("second-native.sqlite3")
        normalized = path.with_name("second-normalized.sqlite3")
        db = Path(connections["default"].settings_dict["NAME"])
        connections.close_all()
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro", uri=True)) as source, closing(sqlite3.connect(native)) as backup:
            source.backup(backup)
        first_hash = _hash(native)
        exported = export_native(native, first_hash, normalized, confirm_disposable_fixture=True)
        assert _hash(native) == first_hash
        assert exported["counts"]["prior_import"] == 1
        second_report, _, second_rows = inspect(normalized, exported["source_sha256"])
        assert second_rows["prior_import"][row.pk]["report"] == report
        assert exported["counts"]["prior_reference"] == sum(report["counts"].values())
        normalized.with_suffix(".sha").write_text(exported["source_sha256"], encoding="ascii")
        # An exact second export cannot overwrite its independently retained backup.
        try:
            export_native(native, first_hash, normalized, confirm_disposable_fixture=True)
            raise AssertionError("backup overwrite accepted")
        except ConfigurationError:
            pass
        assert _hash(normalized) == exported["source_sha256"]
        with connections["default"].cursor() as cursor:
            cursor.execute("CREATE TABLE ocpp_ocpppolicy(id INTEGER)")
        try:
            generation.apply_locally(**args)
            raise AssertionError("changed OCPP target accepted")
        except ConfigurationError:
            pass
        assert GenerationImport.objects.count() == 1
    """
    subsequent = """
        import django
        django.setup()
        import os
        import sqlite3
        from contextlib import closing
        from pathlib import Path
        from copy import deepcopy
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from django.db import connections
        from apps.configuration.codec import ConfigurationError, digest, loads
        from apps.governance.services import bootstrap_owner
        from apps.recovery import generation, services
        from apps.recovery.models import GenerationImport, HistoricalReference
        from apps.energy.models import CustomerAccount, LedgerEntry
        from apps.workflows.models import ActionIntent, WorkflowInstance
        from arthexis.reconciliation.generation import inspect, _hash
        from arthexis.reconciliation.native_export import export_native
        from arthexis.reconciliation.native_generation import validate_history

        call_command("migrate", verbosity=0, interactive=False)
        owner = get_user_model().objects.create_superuser(username="subsequent-owner")
        bootstrap_owner(actor=owner)
        path = Path(os.environ["ARTHEXIS_NORMALIZED_FIXTURE"]).with_name("second-normalized.sqlite3")
        sha = path.with_suffix(".sha").read_text(encoding="ascii")
        report, archive, rows = inspect(path, sha)
        bad = deepcopy(rows)
        first = next(iter(bad["prior_reference"].values()))
        first["digest"] = "0"*64
        try:
            validate_history(archive, bad)
            raise AssertionError("tampered inherited evidence accepted")
        except ConfigurationError:
            pass
        args = dict(owner_id=owner.pk, source=path, expected_sha256=sha, expected_plan_digest=digest(report),
                    confirm_disposable_clone=True)
        receipt = generation.apply_locally(**args)
        assert generation.apply_locally(**args).pk == receipt.pk
        assert GenerationImport.objects.count() == 1
        assert not ActionIntent.objects.exists() and not WorkflowInstance.objects.exists()
        from django.apps import apps
        assert not list(apps.get_app_config("ocpp").get_models())
        archived_sessions = [loads(item.document["document"])["data"]
                             for item in HistoricalReference.objects.filter(kind="prior_reference", document__kind="ocpp")
                             if loads(item.document["document"])["kind"] == "session"]
        assert len(archived_sessions) == 1
        account = CustomerAccount.objects.get(key="fixture-account")
        assert archived_sessions[0]["account"] == account.pk == 41
        assert LedgerEntry.objects.filter(account=account).count() == 2
        assert not LedgerEntry.objects.filter(account__key="other-account").exists()
        paid = LedgerEntry.objects.get(external_reference="ledger-1")
        assert (paid.account_id, str(paid.delta_kwh), str(paid.amount_mxn)) == (41, "5.1250", "21.78")
        assert archived_sessions[0]["energy_kwh"] == "0.0010"
        prior = HistoricalReference.objects.get(kind="prior_import").document
        assert prior["report"]["uncertain_references"] == 1
        original = [r.document for r in HistoricalReference.objects.filter(kind="prior_reference")
                    if r.document["kind"] == "execution"]
        assert len(original) == 1 and loads(original[0]["document"])["state"] == "uncertain"
        assert not services.diagnostics_locally()["dispatch"]
        # A third capture validates recursive lineage, not only the first hop.
        native = path.with_name("third-native.sqlite3")
        normalized = path.with_name("third-normalized.sqlite3")
        db = Path(connections["default"].settings_dict["NAME"])
        connections.close_all()
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro", uri=True)) as source, closing(sqlite3.connect(native)) as backup:
            source.backup(backup)
        exported = export_native(native, _hash(native), normalized, confirm_disposable_fixture=True)
        third_report, _, third_rows = inspect(normalized, exported["source_sha256"])
        assert third_report["counts"]["prior_import"] == 1
        assert third_rows["prior_import"][receipt.pk]["report"] == report
        assert _hash(path) == sha
    """
    # Construct a v3 receipt using the former mapping, then reconcile it with
    # the current implementation without rewriting its original report.
    legacy = destination.split('        with patch.object(generation, "publish"')[0] + """
        from arthexis.reconciliation import native_generation
        from tests.apps.recovery.legacy_ocpp_fixture import seed_legacy_receipt
        prior, old_report, old_args = seed_legacy_receipt(generation, args, report, native_generation.LEGACY_NATIVE_MAPPING)
        assert prior.report == old_report
        try:
            generation.apply_locally(**old_args)
            raise AssertionError("Legacy native receipt accepted without its original projection")
        except ConfigurationError as exc:
            assert "historical custody verification" in str(exc)
        try:
            generation.apply_locally(**args)
            raise AssertionError("new plan replaced accepted old receipt")
        except ConfigurationError:
            pass
        prior.refresh_from_db()
        assert prior.report == old_report
    """
    for name, script in (("source", source), ("destination", destination), ("subsequent", subsequent), ("legacy", legacy)):
        directory = tmp_path / name
        directory.mkdir()
        env = {**common, "ARTHEXIS_DATA_DIR": str(directory),
               "ARTHEXIS_DATABASE_PATH": str(directory / "db.sqlite3")}
        result = subprocess.run([sys.executable, "-c", textwrap.dedent(script)],
                                cwd=Path(__file__).resolve().parents[3], env=env,
                                capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stdout + result.stderr
