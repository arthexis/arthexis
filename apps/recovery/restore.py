"""Trusted local import into an empty configuration domain, never in-place overwrite."""

from django.core.exceptions import PermissionDenied
from django.db import connection, models

from apps.configuration.codec import ConfigurationError, digest, loads
from apps.configuration.models import Definition, Record, Revision, RevisionDependency
from apps.configuration.services import _dependencies
from apps.configuration.schema import validate_compatible
from apps.governance import services as governance
from apps.governance.models import Delegation, ExternalAccount
from apps.workflows import advanced, definitions
from apps.workflows.models import (
    ActionIntent, DispatchFixtureJob, FixtureReceipt, WorkflowDefinition,
    WorkflowInstance, WorkflowRevision, WorkflowRevisionDependency,
)

from . import bundle, services
from .models import Publication, RecoveryState, Release


def _insert_revision(model, *, pk, **fields):
    """Explicit inserts only into pristine tables; retain portable revision IDs.

    The immutable manager deliberately disallows assigning PKs in ordinary
    use. Only this narrow offline import path inserts prevalidated identities.
    """
    row = model(pk=pk, **fields)
    models.Model.save(row, force_insert=True)
    return row


def _empty():
    return not any(model.objects.exists() for model in (
        Definition, Revision, Record, WorkflowDefinition, WorkflowRevision,
        WorkflowInstance, ActionIntent, FixtureReceipt, DispatchFixtureJob,
        Release, RecoveryState, Publication, ExternalAccount, Delegation,
    ))


def restore_locally(*, owner_id, document, expected_digest, confirm_disposable_clone=False):
    """Import accepted artifact history, NOT database/runtime/authority history.

    Caller is an independently authorized OS operator and must explicitly
    confirm a disposable clone. This operation is unavailable via MCP/HTTP.
    """
    if confirm_disposable_clone is not True or connection.vendor != "sqlite":
        raise ConfigurationError("Explicit disposable SQLite clone required.")
    archive = bundle.verify_envelope(document, expected_digest)
    snapshot = archive["snapshot"]
    with governance._atomic():
        state = governance._lock_owner()
        if state is None or state.owner_id != owner_id:
            raise PermissionDenied("Selected local owner required.")
        owner = governance._owner(state, state.owner)
        if str(state.context_namespace) == archive["source"]["namespace"] or not _empty():
            raise ConfigurationError("Restore requires an empty independent clone.")
        auth = governance.Authority(owner.pk, state.epoch)
        for item in snapshot["configuration"]:
            doc = loads(item["document"])
            definition = Definition.objects.filter(key=item["key"]).first()
            targets = _dependencies(doc)
            if definition is None:
                definition = Definition.objects.create(key=item["key"], draft=doc, updated_by=owner)
            else:
                previous = Revision.objects.get(definition=definition, number=item["number"] - 1)
                validate_compatible(previous.document, doc)
            row = _insert_revision(Revision, pk=item["id"], definition=definition, number=item["number"],
                                   document=doc, digest=item["digest"], reviewed_by=owner, published_by=owner)
            for field, target in targets.items():
                RevisionDependency.objects.create(revision=row, field_id=field, target=target)
            definition.draft = doc
            definition.latest_revision = item["number"]
            definition.save(update_fields=("draft", "latest_revision"))
        for item in snapshot["workflows"]:
            graph = loads(item["document"])
            subject = definitions._subject(graph)
            definition, _ = WorkflowDefinition.objects.get_or_create(key=item["key"], defaults={"draft": graph})
            row = _insert_revision(WorkflowRevision, pk=item["id"], definition=definition,
                                   number=item["number"], graph=graph, digest=item["digest"],
                                   subject_revision=subject, reviewed_by=owner, published_by=owner,
                                   owner_epoch=state.epoch)
            if graph["schema_version"] == 2:
                for child in advanced.validate(graph, subject).values():
                    WorkflowRevisionDependency.objects.create(parent=row, child=child)
            definition.draft = graph
            definition.latest_revision = item["number"]
            definition.save(update_fields=("draft", "latest_revision"))
        # Verify exact restored artifacts and seed before committing state.
        bundle.verify_snapshot(snapshot)
        services._seed()
        if digest(bundle.capture()) != digest(snapshot):
            raise ConfigurationError("Restored artifact set differs.")
        provenance = {**archive["source"], "archive_digest": expected_digest}
        row = services._release(snapshot, auth, "restore", provenance=provenance)
        governance._event(auth, "recovery.restore", "instance", local=True)
        return row
