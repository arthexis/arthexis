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
        from apps.ocpp.models import Charger, Connector, MeterValue, OcppTransaction, StationModel
        from apps.ocpp.models import ChargingProfile, Reservation, ChargerVariable, CertificateRecord
        from apps.ocpp.models import NotificationRecord, MonitoringRecord, OperationalStatusRecord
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
        charger = Charger.objects.create(identity="fixture-charger", station_model=station, node=node,
                                         connection_token_hash="fixture-excluded-token")
        connector = Connector.objects.create(charger=charger, number=1)
        stamp = timezone.now()
        session = OcppTransaction.objects.create(charger=charger, connector=connector, remote_id="fixture-session",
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
        for secret in (b"fixture-excluded-token", b"fixture-excluded-tag", b"fixture-excluded-value", b"excluded-profile-payload", b"excluded-notification-payload"):
            assert secret not in normalized.read_bytes()
        assert normalized.stat().st_mode & 0o077 == 0
        report, archive, rows = inspect(normalized, result["source_sha256"])
        assert rows["source"][1]["sha256"] == fingerprint
        assert rows["attribution"] and rows["release"]
        assert report["mapping"] == "native-fixture-2-to-2-v2"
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
        from apps.ocpp.models import Charger, MeterValue, OcppTransaction, ChargingProfile, Reservation, ChargerVariable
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
        assert not Revision.objects.exists() and not Charger.objects.exists() and not Node.objects.exists()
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
        assert Charger.objects.get().connection_token_hash == "" and not Charger.objects.get().active
        assert OcppTransaction.objects.get().historical and str(OcppTransaction.objects.get().energy_kwh) == "0.0010"
        assert MeterValue.objects.count() == 2
        assert HistoricalReference.objects.filter(kind="ocpp").count() == 13
        assert HistoricalReference.objects.filter(kind="ocpp", document__kind="reservation").exists()
        assert not ChargingProfile.objects.exists() and not Reservation.objects.exists() and not ChargerVariable.objects.exists()
        assert RecoveryState.objects.get().mode == "restored"
        try:
            services.require_dispatch()
            raise AssertionError("restored clone enabled dispatch")
        except ConfigurationError:
            pass
        MeterValue.objects.filter(pk=MeterValue.objects.first().pk).update(value="3.0000")
        try:
            generation.apply_locally(**args)
            raise AssertionError("changed OCPP target accepted")
        except ConfigurationError:
            pass
        assert GenerationImport.objects.count() == 1
    """
    for name, script in (("source", source), ("destination", destination)):
        directory = tmp_path / name
        directory.mkdir()
        env = {**common, "ARTHEXIS_DATA_DIR": str(directory),
               "ARTHEXIS_DATABASE_PATH": str(directory / "db.sqlite3")}
        result = subprocess.run([sys.executable, "-c", textwrap.dedent(script)],
                                cwd=Path(__file__).resolve().parents[3], env=env,
                                capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stdout + result.stderr
