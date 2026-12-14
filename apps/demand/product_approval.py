"""Local owner approval boundary; never exposed as an MCP tool."""

from datetime import timedelta
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict, local_operation

from . import product_operations as operations
from .models import ProductOperationApproval
from . import work_admission


def _validated(operation, arguments):
    if type(operation) is not str or operation not in operations._BY_NAME:
        raise ConfigurationError("Unknown product operation.")
    op = operations._BY_NAME[operation]
    if not op.write:
        raise ConfigurationError("Only local writes require approval.")
    canonical_json(arguments)
    operations._validate(arguments, operations._object(op.properties))
    try:
        command = UUID(arguments["command_id"])
    except ValueError as exc:
        raise ConfigurationError("Invalid command UUID.") from exc
    if str(command) != arguments["command_id"]:
        raise ConfigurationError("Canonical command UUID required.")
    return command


def _binding(auth, operation, arguments, *, phase=None):
    command = _validated(operation, arguments)
    namespace = OwnerState.objects.get(pk=1).context_namespace
    binding = {"operation": operation, "arguments": arguments,
               "actor_id": auth.actor_id, "owner_epoch": auth.owner_epoch,
               "namespace": str(namespace)}
    work = work_admission.evidence(operation, arguments, phase=phase)
    if work:
        binding["work"] = work
    fingerprint = digest(binding)
    return command, namespace, fingerprint


def preview(*, actor, operation, arguments):
    """Exact approval preview. No approval or domain mutation is created."""
    _validated(operation, arguments)
    work_admission.prepare(actor, operation, arguments, "preview")
    with local_operation(actor=actor, operation="product.approval.preview", resource="products") as auth:
        _, _, fingerprint = _binding(auth, operation, arguments, phase="preview")
        return {"operation": operation, "arguments": arguments, "approval_digest": fingerprint,
                "owner_epoch": auth.owner_epoch}


def approve(*, actor, operation, arguments, expected_digest):
    """Trusted manual owner interaction only; never call from agent dispatch."""
    with local_operation(actor=actor, operation="product.approval.confirm", resource="products") as auth:
        command, namespace, fingerprint = _binding(auth, operation, arguments)
        if expected_digest != fingerprint:
            raise GovernanceConflict("Approval payload or authority changed.")
        prior = ProductOperationApproval.objects.filter(command_id=command).first()
        if prior:
            if (prior.arguments_digest != fingerprint or prior.actor_id != auth.actor_id
                    or prior.owner_epoch != auth.owner_epoch or prior.namespace != namespace
                    or prior.operation != operation or prior.expires_at <= timezone.now()):
                raise GovernanceConflict("Approval command identity unavailable.")
            return prior.pk
        return ProductOperationApproval.objects.create(
            command_id=command, operation=operation, arguments_digest=fingerprint,
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch, namespace=namespace,
            expires_at=timezone.now() + timedelta(minutes=15),
        ).pk


def execute(*, actor, operation, arguments, approval_id=None):
    """Common Admin and fixture adapter execution; receipts remain domain-owned."""
    if type(operation) is not str or operation not in operations._BY_NAME:
        raise ConfigurationError("Unknown product operation.")
    if not operations._BY_NAME[operation].write:
        if approval_id is not None:
            raise ConfigurationError("Read operation does not accept approval.")
        return operations.call(actor=actor, operation=operation, arguments=arguments)
    if type(approval_id) is not int or not 1 <= approval_id <= 2**53 - 1:
        raise PermissionDenied("Exact owner approval required.")
    command = _validated(operation, arguments)
    with local_operation(actor=actor, operation="product.approval.prepare", resource="products") as auth:
        row = ProductOperationApproval.objects.filter(pk=approval_id).first()
        if (row is None or row.command_id != command or row.operation != operation
                or row.actor_id != auth.actor_id or row.owner_epoch != auth.owner_epoch
                or row.namespace != OwnerState.objects.get(pk=1).context_namespace
                or row.expires_at <= timezone.now()):
            raise PermissionDenied("Exact current owner approval required.")
    work_admission.prepare(actor, operation, arguments, "dispatch")
    with local_operation(actor=actor, operation="product.approval.execute", resource="products") as auth:
        command, namespace, fingerprint = _binding(auth, operation, arguments, phase="dispatch")
        row = ProductOperationApproval.objects.filter(pk=approval_id).first()
        if (row is None or row.command_id != command or row.operation != operation
                or row.arguments_digest != fingerprint or row.actor_id != auth.actor_id
                or row.owner_epoch != auth.owner_epoch or row.namespace != namespace
                or row.expires_at <= timezone.now()):
            raise PermissionDenied("Exact current owner approval required.")
        return operations.call(actor=actor, operation=operation, arguments=arguments)
