"""Explicit local service adapters. No dynamic handler lookup, I/O or provider activation."""

from copy import deepcopy
from dataclasses import dataclass
from uuid import UUID

from django.core.exceptions import ObjectDoesNotExist
from django.db import IntegrityError, transaction
from django.utils.dateparse import parse_datetime

from apps.configuration import services as config
from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.configuration.models import Definition, Revision
from apps.demand import changes
from apps.demand.product_operations import ID, CURSOR, LIMIT, KEY, COMMAND, NULL_ID, _object, _validate
from apps.deployments import services as deployment
from apps.governance import services as governance
from apps.governance.models import Delegation, ExternalAccount, LocalOperationReceipt, OwnerState
from apps.recovery import services as recovery

TEXT = {"type": "string", "maxLength": 160}
DIGEST = {"type": "string", "maxLength": 64}
BOOL = {"type": "boolean"}
OBJ = {"type": "object"}
PAGE = {"after_id": CURSOR, "limit": LIMIT}
VERSION = {"expected_version": ID}
DEFINITION = {"definition_id": ID, **VERSION}
PACKAGE = {"package_id": ID, **VERSION}
PLAN = {
    "package_id": ID, "pull_id": ID, "catalog_id": KEY,
    "targets": {"type": "array", "minItems": 1, "maxItems": 32, "items": KEY},
    "phase": {"type": "string", "enum": ["canary", "rollout"]},
    "operation": {"type": "string", "enum": ["install", "update"]},
    "revision": {"type": "string", "maxLength": 40},
    "extra_vars": OBJ, "canary_acceptance": NULL_ID,
}


def _version(row):
    return {"id": row.pk, "version": row.version}


def _identity(row):
    return {"id": row.pk}


def _definition(*, actor, definition_id):
    with governance.local_operation(actor=actor, operation="configuration.definition.inspect", resource=f"definition:{definition_id}"):
        row = Definition.objects.get(pk=definition_id)
        return {"id": row.pk, "key": row.key, "version": row.version, "latest_revision": row.latest_revision,
                "draft": row.draft, "reviewed_digest": row.reviewed_digest}


def _revision(*, actor, revision_id):
    with governance.local_operation(actor=actor, operation="configuration.revision.inspect", resource=f"revision:{revision_id}"):
        row = Revision.objects.get(pk=revision_id)
        return {"id": row.pk, "definition_id": row.definition_id, "number": row.number, "document": row.document, "digest": row.digest}


def _list_definitions(*, actor, after_id, limit):
    with governance.local_operation(actor=actor, operation="configuration.definition.list", resource="configuration"):
        rows = list(Definition.objects.filter(pk__gt=after_id).order_by("pk").values("id", "key", "version", "latest_revision")[:limit + 1])
        return _page(rows, limit)


def _page(rows, limit):
    return {"items": rows[:limit], "next_after_id": rows[limit - 1]["id"] if len(rows) > limit else None}


def _list_grants(*, actor, after_id, limit):
    with governance.local_operation(actor=actor, operation="delegation.list", resource="governance") as auth:
        rows = list(Delegation.objects.filter(owner_epoch=auth.owner_epoch, pk__gt=after_id).order_by("pk")[:limit + 1])
        return _page([{"id": r.pk, "version": r.version, "recipient_id": r.recipient_id,
                       "task": r.task, "capabilities": r.capabilities, "expires_at": r.expires_at.isoformat(),
                       "revoked": r.revoked_at is not None} for r in rows], limit)


def _list_accounts(*, actor, after_id, limit):
    with governance.local_operation(actor=actor, operation="account.list", resource="governance") as auth:
        rows = list(ExternalAccount.objects.filter(owner_epoch=auth.owner_epoch, pk__gt=after_id).order_by("pk")[:limit + 1])
        return _page([{"id": r.pk, "version": r.version, "provider": r.provider, "subject": r.subject,
                       "revoked": r.revoked_at is not None} for r in rows], limit)


def _grant(*, actor, expires_at, **arguments):
    expires = parse_datetime(expires_at)
    return _version(governance.grant_task(actor=actor, expires_at=expires, **arguments))


def _account(*, actor, provider, subject):
    # Credential references are deliberately not accepted through this adapter.
    return _version(governance.link_account(actor=actor, provider=provider, subject=subject))


def _receipt(*, actor, command_id):
    try:
        command = UUID(command_id)
        if str(command) != command_id:
            raise ValueError
    except ValueError as exc:
        raise ConfigurationError("Canonical command UUID required.") from exc
    with governance.local_operation(actor=actor, operation="local.adapter.receipt", resource="admin") as auth:
        namespace = OwnerState.objects.get(pk=1).context_namespace
        row = LocalOperationReceipt.objects.select_related("approval").filter(
            approval__command_id=command, approval__actor_id=auth.actor_id,
            approval__owner_epoch=auth.owner_epoch, approval__namespace=namespace,
        ).first()
        if row is None:
            return {"status": "not_recorded", "command_id": command_id}
        if digest(row.result) != row.result_digest:
            raise governance.GovernanceConflict("Receipt integrity conflict.")
        return {"status": "completed", "command_id": command_id, "operation": row.approval.operation,
                "result": row.result, "result_digest": row.result_digest}


def _wrap(handler, projection):
    def execute(**kwargs):
        return projection(handler(**kwargs))
    return execute


def _freeze(*, actor, command_id, **arguments):
    plan = deployment.freeze(actor=actor, command_id=UUID(command_id), **arguments)
    return {"id": plan.pk, "digest": plan.digest, "apply_available": False}


def _approval(*, actor, **arguments):
    row = deployment.approve(actor=actor, **arguments)
    return {"id": row.pk, "digest": row.digest, "apply_available": False}


def _decision(row):
    return {"id": row.pk, "sequence": row.sequence, "kind": row.kind, "evidence_digest": row.evidence_digest}


def _package_line(row):
    return {"id": row.pk}


@dataclass(frozen=True)
class Operation:
    name: str
    permission: str
    properties: dict
    handler: object
    write: bool = False
    result: dict | None = None
    domain_command: bool = False

    def contract(self):
        props = deepcopy(self.properties)
        if self.write:
            props["command_id"] = COMMAND.copy()
        return {"id": self.name, "permission": self.permission, "input_schema": _object(props),
                "result_schema": deepcopy(self.result or OBJ),
                "effect": "local_write" if self.write else "read_with_local_audit",
                "manual_path": "admin:owner-operations", "principal": "verified_current_owner",
                "receipt_policy": "atomic_local_approval_receipt" if self.write else "local_audit",
                "availability": "explicit_unregistered_owner_fixture"}


VRESULT = _object({"id": ID, "version": ID})
IRESULT = _object({"id": ID})
DRESULT = _object({"id": ID, "sequence": ID, "kind": KEY, "evidence_digest": DIGEST})
PRESULT = _object({"id": ID, "digest": DIGEST, "apply_available": BOOL})


def _op(name, permission, props, handler, write=False, result=None, domain_command=False):
    return Operation("arthexis_" + name, permission, props, handler, write, result, domain_command)


OPERATIONS = (
    _op("configuration_list", "configuration.definition.list", PAGE, _list_definitions),
    _op("configuration_inspect", "configuration.definition.inspect", {"definition_id": ID}, _definition),
    _op("configuration_revision", "configuration.revision.inspect", {"revision_id": ID}, _revision),
    _op("configuration_create", "configuration.definition.create", {"key": KEY, "document": OBJ}, _wrap(config.create_definition, _version), True, VRESULT),
    _op("configuration_save", "configuration.definition.update", {**DEFINITION, "document": OBJ}, _wrap(config.save_draft, _version), True, VRESULT),
    _op("configuration_review", "configuration.definition.review", DEFINITION, _wrap(config.review_draft, _version), True, VRESULT),
    _op("configuration_publish", "configuration.definition.publish", DEFINITION, _wrap(config.publish_draft, _identity), True, IRESULT),
    _op("record_read", "configuration.record.read", {"record_id": ID}, config.read_record),
    _op("record_create", "configuration.record.create", {"revision_id": ID, "values": OBJ, "relations": OBJ, "native_node_id": NULL_ID}, _wrap(config.create_record, _version), True, VRESULT),
    _op("record_update", "configuration.record.update", {"record_id": ID, **VERSION, "values": OBJ, "relations": OBJ}, _wrap(config.update_record, _version), True, VRESULT),
    _op("delegation_list", "delegation.list", PAGE, _list_grants),
    _op("delegation_grant", "delegation.grant", {"recipient_id": ID, "task": KEY, "expires_at": TEXT, "capabilities": {"type": "array", "minItems": 1, "maxItems": 128, "items": _object({"operation": TEXT, "resource": TEXT})}}, _grant, True, VRESULT),
    _op("delegation_revoke", "delegation.revoke", {"delegation_id": ID, **VERSION}, _wrap(governance.revoke_task, _version), True, VRESULT),
    _op("account_list", "account.list", PAGE, _list_accounts),
    _op("account_link", "account.link", {"provider": KEY, "subject": TEXT}, _account, True, VRESULT),
    _op("account_revoke", "account.revoke", {"account_id": ID, **VERSION}, _wrap(governance.revoke_account, _version), True, VRESULT),
    _op("package_create", "change.package.create", {"demand_id": ID, "record_id": ID}, _wrap(changes.create_package, _version), True, VRESULT),
    _op("package_add_line", "change.line.add", {**PACKAGE, "record_id": ID}, _wrap(changes.add_line, _package_line), True, IRESULT),
    _op("package_link_pull", "change.pull.link", {**PACKAGE, "line_id": ID, "pull_id": ID}, _wrap(changes.link_pull, _identity), True, IRESULT),
    _op("package_preview", "change.package.preview", {"package_id": ID}, changes.preview),
    _op("package_review", "change.package.review", {**PACKAGE, "approval_digest": DIGEST}, _wrap(changes.review, _decision), True, DRESULT),
    _op("package_accept", "change.package.accept", PACKAGE, _wrap(changes.accept, _decision), True, DRESULT),
    _op("deployment_preview", "deployment.plan.preview", PLAN, deployment.preview),
    _op("deployment_freeze", "deployment.plan.freeze", {**PLAN, "expected_digest": DIGEST}, _freeze, True, PRESULT, True),
    _op("deployment_approve", "deployment.plan.approve", {"plan_id": ID, "expected_digest": DIGEST}, _approval, True, PRESULT),
    _op("deployment_inspect", "deployment.plan.inspect", {"plan_id": ID}, deployment.inspect),
    _op("deployment_observe", "deployment.state.inspect", {"catalog_id": KEY, "target": KEY, "desired_revision": {"type": "string", "maxLength": 40}}, deployment.observe_state),
    _op("recovery_diagnostics", "recovery.diagnostics", {}, recovery.diagnostics),
    _op("local_receipt", "local.adapter.receipt", {"command_id": COMMAND}, _receipt),
)
BY_NAME = {op.name: op for op in OPERATIONS}


def validate(operation, arguments):
    if type(operation) is not str or operation not in BY_NAME:
        raise ConfigurationError("Unknown local operation.")
    op = BY_NAME[operation]
    canonical_json(arguments)
    _validate(arguments, op.contract()["input_schema"])
    if op.write:
        try:
            if str(UUID(arguments["command_id"])) != arguments["command_id"]:
                raise ValueError
        except ValueError as exc:
            raise ConfigurationError("Canonical command UUID required.") from exc
    return op


def invoke(*, actor, operation, arguments):
    op = validate(operation, arguments)
    values = dict(arguments)
    if op.write and not op.domain_command:
        values.pop("command_id")
    try:
        with transaction.atomic():
            result = op.handler(actor=actor, **values)
            canonical_json(result)
            _validate(result, op.result or OBJ)
            return result
    except governance.GovernanceConflict:
        raise
    except (ValueError, ObjectDoesNotExist, IntegrityError) as exc:
        raise ConfigurationError("Invalid, conflicting or unavailable local operation.") from exc
