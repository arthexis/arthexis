"""Retirement orchestration for a trusted, fenced provider; no live adapter yet."""
from uuid import UUID, uuid5

from django.db import connection
from django.db.models import Q
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, local_operation
from . import products
from .models import ProductRevision, Repository, RepositoryRetirement
from .retirement import _plan


def _local_plan(plan):
    return {k: v for k, v in plan.items() if k not in ("digest", "inventory_digest")}


def _outside_transaction():
    if connection.in_atomic_block:
        raise ConfigurationError("Retirement requires a durable transaction boundary.")


def _identity(row):
    return {"name": row.name, "id": row.external_id}


def _receipt(identity, value):
    if type(value) is not dict or value.get("deleted") is not True or value != {**identity, "deleted": True}:
        raise GovernanceConflict("Provider deletion not independently verified.")
    return value


def _trusted_inventory(session):
    """Require coverage of the independently enumerated GWay fleet."""
    nodes = session.tracked_nodes()
    inventory = session.inventory()
    if (type(nodes) is not list or not nodes or not all(type(n) is str and n for n in nodes)
            or len(nodes) != len(set(nodes))
            or type(inventory) is not dict or type(inventory.get("nodes")) is not list
            or not set(nodes).issubset({r.get("node") for r in inventory["nodes"] if type(r) is dict and type(r.get("node")) is str})):
        raise GovernanceConflict("Authoritative fleet coverage unavailable.")
    return inventory


def _finish(*, actor, command_id, receipt, inventory):
    with local_operation(actor=actor, operation="repository.retirement.complete",
                         resource=f"retirement:{command_id}") as auth:
        row = RepositoryRetirement.objects.select_related("repository").get(command_id=command_id)
        if row.actor_id != auth.actor_id or row.owner_epoch != auth.owner_epoch:
            raise GovernanceConflict("Retirement owner changed.")
        _receipt(_identity(row.repository), receipt)
        if row.state == "completed":
            return row
        if digest(row.plan) != row.digest:
            raise GovernanceConflict("Retirement intent integrity mismatch.")
        plan = _plan(row.repository, inventory)
        if not plan["eligible"] or _local_plan(plan) != row.plan:
            raise GovernanceConflict("Catalog changed; reconcile before completing retirement.")
        for item in plan["products"]:
            rev = ProductRevision.objects.get(pk=item["pk"])
            doc = products._describe(rev)
            components = [c for c in doc["components"] if c["repository_id"] != row.repository_id]
            products.revise(actor=actor, key=doc["key"], expected_revision=rev.number,
                command_id=uuid5(command_id, doc["key"]), name=rev.name,
                lifecycle=rev.lifecycle, components=components, metadata=rev.metadata,
                metadata_schema_id=rev.metadata_schema_id)
        repo = row.repository
        repo.status = "retired"
        repo.enabled = False
        repo.version += 1
        repo.save(update_fields=("status", "enabled", "version"))
        row.state = "completed"
        row.receipt = receipt
        row.completed_at = timezone.now()
        row.save(update_fields=("state", "receipt", "completed_at"))
        return row


def execute(*, actor, repository_id, command_id, inventory, expected_digest, provider):
    """Persist intent, execute once under a provider fence, then verify and reconcile.

    Provider.guard(identity) MUST exclude deployment and identity races and yield
    a trusted session with complete fleet coverage and independent deletion proof.
    """
    _outside_transaction()
    if not isinstance(command_id, UUID):
        raise ConfigurationError("Command UUID required.")
    with local_operation(actor=actor, operation="repository.retirement.authorize",
                         resource=f"repository:{repository_id}") as auth:
        repo = Repository.objects.get(pk=repository_id)
        if RepositoryRetirement.objects.filter(repository=repo).exists():
            raise GovernanceConflict("Existing retirement; reconcile, never repeat deletion.")
        reviewed = _plan(repo, inventory)
        if reviewed["digest"] != expected_digest or not reviewed["eligible"]:
            raise GovernanceConflict("Retirement preview changed or blocked.")
        identity = _identity(repo)
        epoch = auth.owner_epoch
    with provider.guard(identity) as session:
        fresh = _trusted_inventory(session)
        if session.identity() != identity:
            raise GovernanceConflict("Repository identity changed.")
        with local_operation(actor=actor, operation="repository.retirement.intent",
                             resource=f"repository:{repository_id}") as auth:
            repo = Repository.objects.get(pk=repository_id)
            plan = _plan(repo, fresh)
            if auth.owner_epoch != epoch or not plan["eligible"] or _local_plan(plan) != _local_plan(reviewed):
                raise GovernanceConflict("Retirement plan changed or blocked.")
            if RepositoryRetirement.objects.filter(Q(repository=repo) | Q(command_id=command_id)).exists():
                raise GovernanceConflict("Existing retirement.")
            local = _local_plan(plan)
            RepositoryRetirement.objects.create(command_id=command_id, repository=repo,
                plan=local, digest=digest(local), actor_id=auth.actor_id, owner_epoch=epoch)
        session.delete_exact(identity)
        return _finish(actor=actor, command_id=command_id, receipt=session.verify_deleted(identity),
                       inventory=_trusted_inventory(session))


def reconcile(*, actor, command_id, provider):
    """Recover a durable uncertain intent by observation only; never re-delete."""
    _outside_transaction()
    with local_operation(actor=actor, operation="repository.retirement.reconcile",
                         resource=f"retirement:{command_id}") as auth:
        row = RepositoryRetirement.objects.select_related("repository").get(command_id=command_id)
        if row.actor_id != auth.actor_id or row.owner_epoch != auth.owner_epoch:
            raise GovernanceConflict("Retirement owner changed.")
        if row.state == "completed":
            return row
        identity = _identity(row.repository)
    with provider.guard(identity) as session:
        return _finish(actor=actor, command_id=command_id, receipt=session.verify_deleted(identity),
                       inventory=_trusted_inventory(session))
