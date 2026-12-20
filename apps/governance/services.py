"""Shared local admission services; never grant external execution authority."""

import os
import re
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import F
from django.utils import timezone

from .models import Delegation, ExternalAccount, GovernanceEvent, OwnerState

# Closed registry; extend deliberately as domain adapters become available.
DELEGABLE = frozenset({"configuration.record.read", "configuration.record.update"})
RESOURCE = re.compile(r"record:[1-9][0-9]{0,18}")
IDENTIFIER = re.compile(r"[a-z][a-z0-9_-]{0,79}")
SUBJECT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{0,159}")


class GovernanceConflict(ValueError):
    """Stale version or concurrent state change; refresh explicitly."""


@dataclass(frozen=True)
class Authority:
    actor_id: int
    owner_epoch: int
    delegation_id: int | None = None
    task: str = ""
    operator_id: int | None = None
    channel: str = "direct"


def _deny():
    raise PermissionDenied("Operation unavailable to this authority.")


def _actor(actor):
    if not getattr(actor, "is_authenticated", False) or not actor.pk:
        _deny()
    current = get_user_model().objects.filter(pk=actor.pk, is_active=True).first()
    if current is None:
        _deny()
    return current


def _owner(state, actor):
    current = _actor(actor)
    if state is None or current.pk != state.owner_id or not current.is_superuser:
        _deny()
    return current


@contextmanager
def _atomic():
    try:
        with transaction.atomic():
            yield
    except OperationalError as exc:
        if "locked" in str(exc).lower() or "busy" in str(exc).lower():
            raise GovernanceConflict("Concurrent governance change; refresh.") from exc
        raise


def _lock_owner():
    # SQLite write lock precedes reads of grants or business records. No remote
    # operation may run inside this transaction. No SELECT FOR UPDATE assumption.
    OwnerState.objects.filter(pk=1).update(epoch=F("epoch"))
    return OwnerState.objects.filter(pk=1).first()


def _event(authority, operation, resource, *, local=False):
    GovernanceEvent.objects.create(
        actor_id=authority.actor_id, owner_epoch=authority.owner_epoch,
        operator_id=authority.operator_id, channel="local" if local else authority.channel,
        delegation_id=authority.delegation_id, task=authority.task,
        operation=operation, resource=resource,
        origin="local_operator" if local else "authenticated",
        local_uid=getattr(os, "geteuid", lambda: None)() if local else None,
    )


def bootstrap_owner(*, actor):
    """Select an existing active superuser once; no account or credential creation."""
    with _atomic():
        state = _lock_owner()
        current = _actor(actor)
        if not current.is_superuser:
            _deny()
        if state is not None:
            _deny()
        try:
            with transaction.atomic():
                state = OwnerState.objects.create(owner=current)
        except IntegrityError as exc:
            raise GovernanceConflict("Owner already initialized.") from exc
        _event(Authority(current.pk, state.epoch), "owner.bootstrap", "instance", local=True)
        return state


def recover_owner_locally(*, owner_id, expected_epoch):
    """Trusted offline operator entrypoint only, never a remote operation.

    Caller must be the independently authorized local OS operator. Does not
    change Django users, external accounts, provider permissions or credentials.
    """
    if type(expected_epoch) is not int or expected_epoch < 1:
        raise GovernanceConflict("Expected current owner epoch.")
    with _atomic():
        state = _lock_owner()
        if state is None or state.epoch != expected_epoch:
            raise GovernanceConflict("Owner epoch changed or not initialized.")
        candidate = get_user_model().objects.filter(
            pk=owner_id, is_active=True, is_superuser=True
        ).first()
        if candidate is None:
            _deny()
        previous = state.owner_id
        state.owner = candidate
        state.epoch += 1
        state.save(update_fields=("owner", "epoch"))
        # Invalidate unpublished approvals from the previous owner epoch.
        from apps.configuration.models import Definition

        Definition.objects.filter(reviewed_by__isnull=False).update(
            reviewed_by=None, reviewed_digest="", version=F("version") + 1,
        )
        # Initialized self-hosted instances require a new explicit dispatch
        # admission after independent owner recovery; restored clones stay fenced.
        from apps.recovery.models import RecoveryState

        RecoveryState.objects.filter(pk=1).exclude(mode="restored").update(
            mode="paused", version=F("version") + 1,
        )
        _event(
            Authority(candidate.pk, state.epoch),
            "owner.local_recovery", f"previous-owner:{previous}", local=True,
        )
        return state


def _capabilities(capabilities):
    if type(capabilities) is not list or not 1 <= len(capabilities) <= 128:
        raise ValueError("Provide bounded exact operation/resource pairs.")
    normalized = []
    seen = set()
    for item in capabilities:
        if type(item) is not dict or item.keys() != {"operation", "resource"}:
            raise ValueError("Invalid delegation capability.")
        op, resource = item["operation"], item["resource"]
        if (
            type(op) is not str or op not in DELEGABLE
            or type(resource) is not str or RESOURCE.fullmatch(resource) is None
            or (op, resource) in seen
        ):
            raise ValueError("Unsupported or duplicate delegation capability.")
        seen.add((op, resource))
        normalized.append({"operation": op, "resource": resource})
    return sorted(normalized, key=lambda item: (item["operation"], item["resource"]))


def grant_task(*, actor, recipient_id, task, capabilities, expires_at):
    """Issue exact, non-transitive task authority to an existing local identity."""
    if type(task) is not str or IDENTIFIER.fullmatch(task) is None:
        raise ValueError("Invalid task identifier.")
    normalized = _capabilities(capabilities)
    now = timezone.now()
    if (
        not isinstance(expires_at, datetime) or timezone.is_naive(expires_at)
        or not now < expires_at <= now + timedelta(days=30)
    ):
        raise ValueError("Delegation must expire within thirty days.")
    with _atomic():
        state = _lock_owner()
        current = _owner(state, actor)
        from apps.configuration.models import Record

        record_ids = {int(item["resource"].split(":")[1]) for item in normalized}
        if max(record_ids) > 2**63 - 1 or Record.objects.filter(pk__in=record_ids).count() != len(record_ids):
            raise ValueError("Delegated resource does not exist.")
        recipient = get_user_model().objects.filter(
            pk=recipient_id, is_active=True, is_superuser=False, is_staff=False
        ).first()
        if recipient is None:
            _deny()
        grant = Delegation.objects.create(
            owner_epoch=state.epoch, recipient=recipient, task=task,
            capabilities=normalized, expires_at=expires_at,
        )
        _event(Authority(current.pk, state.epoch, grant.pk, task),
               "delegation.grant", f"delegation:{grant.pk}")
        return grant


def revoke_task(*, actor, delegation_id, expected_version):
    """Revoke a grant, serialized with local admitted operations."""
    if type(expected_version) is not int or expected_version < 1:
        raise GovernanceConflict("Expected current grant version.")
    with _atomic():
        state = _lock_owner()
        current = _owner(state, actor)
        grant = Delegation.objects.filter(
            pk=delegation_id, owner_epoch=state.epoch, revoked_at__isnull=True
        ).first()
        if grant is None or grant.version != expected_version:
            raise GovernanceConflict("Grant changed or unavailable.")
        grant.revoked_at = timezone.now()
        grant.version += 1
        grant.save(update_fields=("revoked_at", "version"))
        _event(Authority(current.pk, state.epoch, grant.pk, grant.task),
               "delegation.revoke", f"delegation:{grant.pk}")
        return grant


def _authorize(state, actor, operation, resource, delegation_id, task):
    current = _actor(actor)
    if state is None:
        _deny()
    # A deactivated/demoted primary owner invalidates delegated authority too.
    if not get_user_model().objects.filter(
        pk=state.owner_id, is_active=True, is_superuser=True
    ).exists():
        _deny()
    if delegation_id is None and task is None:
        from .operator_sessions import resolve_attribution

        attributed = resolve_attribution(state, current, operation)
        if attributed is not None:
            return attributed
        _owner(state, current)
        return Authority(current.pk, state.epoch)
    if (
        current.is_superuser or current.is_staff or delegation_id is None
        or type(task) is not str or operation not in DELEGABLE
    ):
        _deny()
    grant = Delegation.objects.filter(
        pk=delegation_id, owner_epoch=state.epoch, recipient_id=current.pk,
        task=task, revoked_at__isnull=True, expires_at__gt=timezone.now(),
    ).first()
    if grant is None:
        _deny()
    try:
        capabilities = _capabilities(grant.capabilities)
    except ValueError:
        _deny()
    if {"operation": operation, "resource": resource} not in capabilities:
        _deny()
    return Authority(current.pk, state.epoch, grant.pk, grant.task)


def authorize(*, actor, operation, resource, delegation_id=None, task=None):
    """Read-only authority check, not a reusable grant or execution receipt."""
    return _authorize(
        OwnerState.objects.filter(pk=1).first(), actor, operation, resource,
        delegation_id, task,
    )


@contextmanager
def local_operation(*, actor, operation, resource, delegation_id=None, task=None,
                    audit_local=False):
    """Atomically admit and audit a bounded local operation with its domain writes.

    audit_local records an already trusted OS entrypoint; it never changes
    authorization or permits a different actor. Remote adapters leave it false.
    """
    with _atomic():
        authority = _authorize(
            _lock_owner(), actor, operation, resource, delegation_id, task,
        )
        yield authority
        _event(authority, operation, resource, local=audit_local)


def link_account(*, actor, provider, subject, credential_ref=None):
    """Record an external account association, not proof of provider authority."""
    if (
        type(provider) is not str or IDENTIFIER.fullmatch(provider) is None
        or type(subject) is not str or SUBJECT.fullmatch(subject) is None
        or (credential_ref is not None and not isinstance(credential_ref, UUID))
    ):
        raise ValueError("Invalid external identity or opaque credential reference.")
    with _atomic():
        state = _lock_owner()
        current = _owner(state, actor)
        account = ExternalAccount.objects.create(
            owner_epoch=state.epoch, provider=provider, subject=subject,
            credential_ref=credential_ref,
        )
        _event(Authority(current.pk, state.epoch), "account.link", f"account:{account.pk}")
        return account


def revoke_account(*, actor, account_id, expected_version):
    """Revoke the local association; external revocation is a provider operation."""
    if type(expected_version) is not int or expected_version < 1:
        raise GovernanceConflict("Expected current account version.")
    with _atomic():
        state = _lock_owner()
        current = _owner(state, actor)
        account = ExternalAccount.objects.filter(
            pk=account_id, owner_epoch=state.epoch, revoked_at__isnull=True
        ).first()
        if account is None or account.version != expected_version:
            raise GovernanceConflict("Account changed or unavailable.")
        account.revoked_at = timezone.now()
        account.version += 1
        account.save(update_fields=("revoked_at", "version"))
        _event(Authority(current.pk, state.epoch), "account.revoke", f"account:{account.pk}")
        return account


def migrate_gway_operator_association(*, actor, account_id, expected_epoch, expected_version, replacement_subject):
    """One-time compatibility migration to Watchtower's enrolled stable principal.

    Ordinary credential rotation must not call this service. Only the independent
    owner can approve a mismatch of the existing association and stable identity.
    Preserve the retired association, owner epoch and historical receipts.
    """
    if (type(account_id) is not int or account_id < 1
            or type(expected_epoch) is not int or expected_epoch < 1
            or type(expected_version) is not int or expected_version < 1
            or type(replacement_subject) is not str
            or re.fullmatch(r"[0-9a-f]{24}", replacement_subject) is None):
        raise ValueError("Invalid rotation selector.")
    with _atomic():
        state = _lock_owner()
        current = _owner(state, actor)
        if state.epoch != expected_epoch:
            raise GovernanceConflict("Owner epoch changed.")
        if GovernanceEvent.objects.filter(operation="account.gway_operator_migration").exists():
            raise GovernanceConflict("Operator association migration already completed.")
        old = ExternalAccount.objects.filter(
            pk=account_id, owner_epoch=state.epoch, provider="gway-remote",
            revoked_at__isnull=True, version=expected_version,
        ).first()
        if old is None or old.subject == replacement_subject:
            raise GovernanceConflict("Association changed or replacement unavailable.")
        if ExternalAccount.objects.filter(
            owner_epoch=state.epoch, provider="gway-remote", subject=replacement_subject,
        ).exists():
            raise GovernanceConflict("Replacement already recorded.")
        # Reuse the canonical owner checks and immutable governance events.
        # The transaction prevents simultaneous admission of both associations.
        # Never copy the previous external credential reference.
        try:
            with transaction.atomic():
                replacement = link_account(
                    actor=current, provider="gway-remote", subject=replacement_subject,
                )
                revoke_account(actor=current, account_id=old.pk, expected_version=expected_version)
                _event(Authority(current.pk, state.epoch), "account.gway_operator_migration",
                       f"account:{replacement.pk}")
        except IntegrityError as exc:
            raise GovernanceConflict("Replacement already recorded.") from exc
        return replacement
