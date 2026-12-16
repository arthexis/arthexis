"""Local-only atomic import of the declared generation fixture."""

from pathlib import Path

from django.apps import apps
from django.core.exceptions import PermissionDenied
from django.db import connection

from apps.base.models import SchemaGeneration
from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.configuration.models import Record, RecordLink, Revision
from apps.events.services import publish
from apps.governance import services as governance
from apps.recovery import services
from apps.recovery.models import GenerationImport, HistoricalReference
from apps.recovery.restore import _empty, _insert_revision, restore_locally
from arthexis.reconciliation import generation
from arthexis.reconciliation.native_generation import LEGACY_NATIVE_MAPPING, NATIVE_MAPPING, PURCHASE_NATIVE_MAPPING, REVERSAL_NATIVE_MAPPING, CONSUMPTION_NATIVE_MAPPING

# Preserve prior accepted plans, but never rehydrate OCPP for a new plan.
ARCHIVE_MAPPINGS = {NATIVE_MAPPING, PURCHASE_NATIVE_MAPPING, REVERSAL_NATIVE_MAPPING, CONSUMPTION_NATIVE_MAPPING, generation.MAPPING, generation.EXTENDED_MAPPING}
PRIOR_MAPPINGS = {
    NATIVE_MAPPING: LEGACY_NATIVE_MAPPING,
    generation.MAPPING: generation.LEGACY_MAPPING,
    generation.EXTENDED_MAPPING: generation.LEGACY_EXTENDED_MAPPING,
}



def _target(source):
    if connection.vendor != "sqlite":
        raise ConfigurationError("Disposable SQLite target required.")
    path = Path(connection.settings_dict["NAME"])
    if not path.is_file() or path.resolve() == Path(source).resolve() or path.samefile(source):
        raise ConfigurationError("Independent file-backed target required.")
    if list(SchemaGeneration.objects.values_list("generation", flat=True)) != [generation.TARGET_GENERATION]:
        raise ConfigurationError("Target generation marker differs.")
    from django.db.migrations.executor import MigrationExecutor

    executor = MigrationExecutor(connection)
    if executor.migration_plan(executor.loader.graph.leaf_nodes()):
        raise ConfigurationError("Target schema must be fully migrated.")


def _pristine():
    if not _empty() or GenerationImport.objects.exists() or HistoricalReference.objects.exists():
        return False
    # No live topology, charger, business, card or provider authority may be
    # hidden behind an otherwise empty configuration domain.
    for label in ("nodes", "ocpp", "cards", "energy", "demand", "deployments", "sigils"):
        if any(model.objects.exists() for model in apps.get_app_config(label).get_models()):
            return False
    return True


def _verify(row, report, rows):
    from apps.workflows.models import ActionIntent, Execution, WorkflowInstance, FixtureReceipt, DispatchFixtureJob
    from apps.governance.models import Delegation, ExternalAccount

    if (row.source_digest != report["source_sha256"] or row.mapping != report["mapping"]
            or any(model.objects.exists() for model in (ActionIntent, Execution, WorkflowInstance,
                                                        FixtureReceipt, DispatchFixtureJob, Delegation, ExternalAccount))):
        raise ConfigurationError("Migration receipt or authority boundary changed.")
    for label in ("demand", "deployments", "sigils"):
        if any(model.objects.exists() for model in apps.get_app_config(label).get_models()):
            raise ConfigurationError("Target contains unexpected operational records.")
    if GenerationImport.objects.count() != 1 or HistoricalReference.objects.exclude(migration=row).exists():
        raise ConfigurationError("Unexpected target migration history.")
    if row.report != report or row.report_digest != digest(report) or row.plan_digest != digest(report):
        raise ConfigurationError("Stored migration report differs.")
    state = services._state()
    if state.mode != "restored" or state.active_id != row.release_id:
        raise ConfigurationError("Rehearsal target no longer matches its migration receipt.")
    from apps.recovery import bundle

    snapshot = services._verified(row.release)
    if (bundle.capture() != snapshot or row.release.origin != "restore"
            or row.event.event_type != "recovery.generation.imported" or row.event.producer != "recovery"
            or row.event.payload != {"source_sha256": report["source_sha256"], "plan_digest": row.plan_digest}):
        raise ConfigurationError("Migration receipt or artifact set differs.")
    from apps.governance.models import OwnerState

    # The exact accepted artifact digest is independently pinned in the plan.
    if digest(snapshot) != report["release_digest"] or str(OwnerState.objects.get(pk=1).context_namespace) == report["source_namespace"]:
        raise ConfigurationError("Imported release or independent identity differs.")
    records = {}
    for record in Record.objects.order_by("pk"):
        records[record.pk] = {"revision": record.revision_id, "version": record.version,
                              "values": record.values,
                              "relations": dict(record.links.values_list("field_id", "target_id"))}
    if records != rows["record"]:
        raise ConfigurationError("Restored records differ from source mapping.")
    from .native_generation import verify_native

    verify_native(rows, archive_only=row.mapping in ARCHIVE_MAPPINGS)
    from .generation_energy import verify_energy

    verify_energy(rows)
    actual = {}
    for item in row.references.order_by("kind", "source_id"):
        if item.digest != digest(item.document):
            raise ConfigurationError("Historical reference digest mismatch.")
        actual.setdefault(item.kind, {})[item.source_id] = item.document
    if actual != {kind: items for kind, items in rows.items() if items}:
        raise ConfigurationError("Historical reference mapping differs.")
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA foreign_key_check")
        if cursor.fetchone() is not None:
            raise ConfigurationError("Target foreign key check failed.")
        cursor.execute("PRAGMA integrity_check")
        if cursor.fetchall() != [("ok",)]:
            raise ConfigurationError("Target SQLite integrity check failed.")
    return row


def apply_locally(*, owner_id, source, expected_sha256, expected_plan_digest, confirm_disposable_clone=False):
    """Single transaction; retry exact receipt, never replay a workflow or effect."""
    if confirm_disposable_clone is not True:
        raise ConfigurationError("Explicit disposable clone confirmation required.")
    report, archive, rows = generation.inspect(source, expected_sha256)
    _target(source)
    with governance._atomic():
        state = governance._lock_owner()
        if state is None or state.owner_id != owner_id:
            raise PermissionDenied("Selected local owner required.")
        owner = governance._owner(state, state.owner)
        auth = governance.Authority(owner.pk, state.epoch)
        prior = GenerationImport.objects.filter(source_digest=expected_sha256).first()
        if prior:
            if prior.actor_id != auth.actor_id or prior.owner_epoch != auth.owner_epoch:
                raise ConfigurationError("Original migration operator epoch required.")
            # The accepted v3 mapping had native OCPP projections. Reconcile
            # it against the original immutable report, not the v4 plan.
            if prior.mapping == PRIOR_MAPPINGS.get(report["mapping"]):
                report = {**report, "mapping": prior.mapping}
            if digest(report) != expected_plan_digest or prior.plan_digest != expected_plan_digest:
                raise ConfigurationError("Exact accepted dry-run plan required.")
            return _verify(prior, report, rows)
        if digest(report) != expected_plan_digest:
            raise ConfigurationError("Exact dry-run plan required.")
        if report['mapping'] not in ARCHIVE_MAPPINGS:
            raise ConfigurationError('Retired mapping cannot create a new receipt.')
        if not _pristine():
            raise ConfigurationError("Migration target is not pristine.")
        release = restore_locally(owner_id=owner.pk, document=canonical_json(archive),
                                  expected_digest=archive["digest"], confirm_disposable_clone=True)
        from .native_generation import restore_nodes

        node_ids = restore_nodes(rows)
        for pk, item in rows["record"].items():
            revision = Revision.objects.get(pk=item["revision"])
            _insert_revision(Record, pk=pk, definition_id=revision.definition_id,
                             revision=revision, version=item["version"], values=item["values"], updated_by=owner,
                             native_node_id=node_ids.get(pk))
        for pk, item in rows["record"].items():
            for field, target in item["relations"].items():
                RecordLink.objects.create(record_id=pk, field_id=field, target_id=target)
        from .generation_energy import restore_energy

        restore_energy(rows)
        event = publish(event_type="recovery.generation.imported", producer="recovery",
                        payload={"source_sha256": expected_sha256, "plan_digest": expected_plan_digest})
        row = GenerationImport.objects.create(source_digest=expected_sha256, plan_digest=expected_plan_digest,
            mapping=report["mapping"], report=report, report_digest=digest(report), release=release,
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch, event=event)
        for kind, items in rows.items():
            for pk, item in items.items():
                HistoricalReference.objects.create(migration=row, kind=kind, source_id=pk,
                                                   document=item, digest=digest(item))
        # Re-read the exact finalized source before committing. This does not
        # authorize any changes on the source or imply a cutover decision.
        latest, _, _ = generation.inspect(source, expected_sha256)
        if latest != report:
            raise ConfigurationError("Source changed during import.")
        _verify(row, report, rows)
        governance._event(auth, "recovery.generation.import", f"generation-import:{row.pk}", local=True)
        return row
