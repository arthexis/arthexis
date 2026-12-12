"""Trusted manual confirmation, shared execution and immutable local receipts."""

from datetime import timedelta
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.models import LocalOperationApproval, LocalOperationReceipt, OwnerState
from apps.governance.services import GovernanceConflict, local_operation

from . import owner_operations as operations


def _binding(auth, operation, arguments):
    op = operations.validate(operation, arguments)
    if not op.write:
        raise ConfigurationError("Only local writes require confirmation.")
    namespace = OwnerState.objects.get(pk=1).context_namespace
    fingerprint = digest({"operation": operation, "arguments": arguments,
                          "actor": auth.actor_id, "epoch": auth.owner_epoch, "namespace": str(namespace)})
    return UUID(arguments["command_id"]), namespace, fingerprint


def preview(*, actor, operation, arguments):
    with local_operation(actor=actor, operation="local.adapter.preview", resource="admin") as auth:
        _, _, fingerprint = _binding(auth, operation, arguments)
        return {"operation": operation, "arguments": arguments, "approval_digest": fingerprint,
                "owner_epoch": auth.owner_epoch, "external_execution": False}


def _matches(row, auth, command, namespace, operation, fingerprint):
    return (row is not None and row.command_id == command and row.operation == operation
            and row.arguments_digest == fingerprint and row.actor_id == auth.actor_id
            and row.owner_epoch == auth.owner_epoch and row.namespace == namespace)


def approve(*, actor, operation, arguments, expected_digest):
    """Trusted manual boundary only: never declared in fixture tool catalog."""
    with local_operation(actor=actor, operation="local.adapter.confirm", resource="admin") as auth:
        command, namespace, fingerprint = _binding(auth, operation, arguments)
        if expected_digest != fingerprint:
            raise GovernanceConflict("Exact confirmed arguments or authority changed.")
        row = LocalOperationApproval.objects.filter(command_id=command).first()
        if row:
            if not _matches(row, auth, command, namespace, operation, fingerprint) or row.expires_at <= timezone.now():
                raise GovernanceConflict("Command confirmation unavailable.")
            return row.pk
        return LocalOperationApproval.objects.create(command_id=command, operation=operation,
            arguments_digest=fingerprint, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch,
            namespace=namespace, expires_at=timezone.now() + timedelta(minutes=15)).pk


def execute(*, actor, operation, arguments, approval_id=None):
    op = operations.validate(operation, arguments)
    if not op.write:
        if approval_id is not None:
            raise ConfigurationError("Read does not accept an approval.")
        return operations.invoke(actor=actor, operation=operation, arguments=arguments)
    if type(approval_id) is not int or not 1 <= approval_id <= 2**53 - 1:
        raise PermissionDenied("Exact owner confirmation required.")
    # Owner lock serializes admission and receipt insertion with all domain writes.
    with local_operation(actor=actor, operation="local.adapter.execute", resource="admin") as auth:
        command, namespace, fingerprint = _binding(auth, operation, arguments)
        row = LocalOperationApproval.objects.filter(pk=approval_id).first()
        if not _matches(row, auth, command, namespace, operation, fingerprint) or row.expires_at <= timezone.now():
            raise PermissionDenied("Exact current owner confirmation required.")
        prior = LocalOperationReceipt.objects.filter(approval=row).first()
        if prior:
            if digest(prior.result) != prior.result_digest:
                raise GovernanceConflict("Receipt integrity conflict.")
            return prior.result
        result = operations.invoke(actor=actor, operation=operation, arguments=arguments)
        LocalOperationReceipt.objects.create(approval=row, result=result, result_digest=digest(result))
        return result
