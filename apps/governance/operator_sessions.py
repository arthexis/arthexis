"""Passwordless, attributable browser admission using existing GWay authority.

Enrollment and revocation are trusted local OS entrypoints only. No bearer
credential is exposed to the browser UI or MCP responses.
"""
import hashlib
import hmac
import re
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import timedelta
from uuid import UUID

from django.contrib.auth import get_user_model
from django.utils import timezone

from .models import BrowserPairing, ExternalAccount, OperatorBinding, OwnerState
from .services import Authority, GovernanceConflict, _atomic, _deny, _event, _lock_owner, _owner

USERNAME = "INTERCAL"
PAIR_TTL = timedelta(minutes=2)
SESSION_TTL = timedelta(minutes=30)
# Deliberately reviewed browser pilot; MCP keeps its existing operation registry.
BROWSER_OPERATIONS = frozenset({
    "admin.access", "repository.activity.list",
    "drive.inspect", "drive.history", "drive.context",
})
attribution = ContextVar("operator_attribution", default=None)


def valid_binding(binding, state):
    if binding is None or state is None or binding.revoked_at is not None or binding.owner_epoch != state.epoch:
        return False
    if not get_user_model().objects.filter(pk=state.owner_id, is_active=True, is_superuser=True).exists():
        return False
    account = binding.account
    user = binding.user
    return (
        account.owner_epoch == state.epoch and account.version == binding.account_version
        and account.revoked_at is None and account.provider == "gway-remote"
        and re.fullmatch(r"[0-9a-f]{24}", account.subject) is not None
        and user.pk != state.owner_id and user.username == USERNAME
        and user.is_active and user.is_staff and not user.is_superuser
        and not user.has_usable_password() and not user.email
        and not user.groups.exists() and not user.user_permissions.exists()
    )


def binding_for_account(account, state):
    # A previously enrolled but revoked/stale binding is not an implicit
    # return to anonymous owner attribution.
    binding = OperatorBinding.objects.filter(account=account).order_by("-pk").first()
    if binding is not None and not valid_binding(binding, state):
        _deny()
    return binding


@contextmanager
def operator_context(binding, channel):
    token = attribution.set((binding.pk, channel) if binding else None)
    try:
        yield
    finally:
        attribution.reset(token)


def resolve_attribution(state, current, operation):
    context = attribution.get()
    if context is None:
        return None
    binding_id, channel = context
    binding = OperatorBinding.objects.filter(pk=binding_id).first()
    if not valid_binding(binding, state):
        _deny()
    if channel == "mcp" and current.pk == state.owner_id:
        return Authority(state.owner_id, state.epoch, operator_id=binding.user_id, channel=channel)
    if channel == "browser" and current.pk == binding.user_id and operation in BROWSER_OPERATIONS:
        return Authority(state.owner_id, state.epoch, operator_id=binding.user_id, channel=channel)
    _deny()


def enroll(*, account_id, expected_epoch, expected_version):
    with _atomic():
        state = _lock_owner()
        if state is None or state.epoch != expected_epoch:
            raise GovernanceConflict("Owner epoch changed.")
        _owner(state, state.owner)
        account = ExternalAccount.objects.filter(pk=account_id, owner_epoch=state.epoch,
                                                provider="gway-remote", revoked_at__isnull=True,
                                                version=expected_version).first()
        if account is None or not re.fullmatch(r"[0-9a-f]{24}", account.subject):
            _deny()
        candidates = list(get_user_model().objects.filter(username__iexact=USERNAME)[:2])
        if len(candidates) > 1:
            _deny()
        user = candidates[0] if candidates else None
        if user is None:
            user = get_user_model()(username=USERNAME, is_staff=True, is_active=True)
            user.set_unusable_password()
            user.save()
        active = OperatorBinding.objects.filter(user=user, revoked_at__isnull=True).first()
        if active is not None:
            if active.account_id != account.pk or not valid_binding(active, state):
                _deny()
            return active
        binding = OperatorBinding.objects.create(user=user, account=account, owner_epoch=state.epoch,
                                                 account_version=account.version)
        if not valid_binding(binding, state):
            _deny()
        _event(Authority(state.owner_id, state.epoch), "operator.enroll", f"binding:{binding.pk}", local=True)
        return binding


def revoke(*, binding_id, expected_epoch):
    with _atomic():
        state = _lock_owner()
        if state is None or state.epoch != expected_epoch:
            raise GovernanceConflict("Owner epoch changed.")
        _owner(state, state.owner)
        binding = OperatorBinding.objects.filter(pk=binding_id, revoked_at__isnull=True).first()
        if binding is None:
            _deny()
        binding.revoked_at = timezone.now()
        binding.save(update_fields=("revoked_at",))
        _event(Authority(state.owner_id, state.epoch), "operator.revoke", f"binding:{binding.pk}", local=True)


def digest(nonce):
    return hashlib.sha256(nonce.encode("ascii")).hexdigest()


def begin(*, nonce):
    with _atomic():
        state = _lock_owner()
        bindings = list(OperatorBinding.objects.filter(revoked_at__isnull=True)[:2])
        if len(bindings) != 1 or not valid_binding(bindings[0], state):
            _deny()
        return BrowserPairing.objects.create(binding=bindings[0], browser_digest=digest(nonce),
                                             expires_at=timezone.now() + PAIR_TTL)


def pair_key(value):
    try:
        key = UUID(value)
        if str(key) == value:
            return key
    except (TypeError, ValueError, AttributeError):
        pass
    _deny()


def approve(*, account, challenge_id):
    with _atomic():
        state = _lock_owner()
        binding = binding_for_account(account, state)
        if binding is None:
            _deny()
        pair = BrowserPairing.objects.filter(key=pair_key(challenge_id), binding=binding,
            expires_at__gt=timezone.now(), consumed_at__isnull=True).first()
        if pair is None:
            _deny()
        if pair.approved_at is None:
            pair.approved_at = timezone.now()
            pair.save(update_fields=("approved_at",))
            _event(Authority(state.owner_id, state.epoch, operator_id=binding.user_id, channel="mcp"),
                   "operator.browser.approve", f"binding:{binding.pk}")
        return {"approved": True}


def consume(*, challenge_id, nonce):
    with _atomic():
        state = _lock_owner()
        pair = BrowserPairing.objects.filter(key=pair_key(challenge_id), expires_at__gt=timezone.now(),
            approved_at__isnull=False, consumed_at__isnull=True).first()
        if (pair is None or not hmac.compare_digest(pair.browser_digest, digest(nonce))
                or not valid_binding(pair.binding, state)):
            _deny()
        pair.consumed_at = timezone.now()
        pair.save(update_fields=("consumed_at",))
        _event(Authority(state.owner_id, state.epoch, operator_id=pair.binding.user_id, channel="browser"),
               "operator.browser.login", f"binding:{pair.binding_id}")
        return pair


def session_binding(*, user, challenge_id, nonce):
    if not isinstance(challenge_id, str) or not isinstance(nonce, str):
        return None
    try:
        key = UUID(challenge_id)
    except ValueError:
        return None
    pair = BrowserPairing.objects.filter(key=key, binding__user_id=user.pk,
        consumed_at__gt=timezone.now() - SESSION_TTL).first()
    if pair is None or not hmac.compare_digest(pair.browser_digest, digest(nonce)):
        return None
    return pair.binding if valid_binding(pair.binding, OwnerState.objects.filter(pk=1).first()) else None


def rename_human_owner(*, expected_epoch, expected_username):
    """Preserve canonical ownership and recovery address; reserve legacy admin.

    The trusted local operator must independently verify email recovery and
    reconcile deployment provisioning beforehand. Never transfer OwnerState.
    """
    from django.core.validators import validate_email
    from django.core.exceptions import ValidationError

    with _atomic():
        state = _lock_owner()
        if state is None or state.epoch != expected_epoch:
            raise GovernanceConflict("Owner epoch changed.")
        owner = _owner(state, state.owner)
        U = get_user_model()
        if owner.username != expected_username or not owner.is_staff or not owner.has_usable_password():
            _deny()
        try:
            validate_email(owner.email)
        except ValidationError:
            _deny()
        if U.objects.filter(email__iexact=owner.email).count() != 1:
            _deny()
        if U.objects.filter(username__iexact="arthexis").exclude(pk=owner.pk).exists():
            _deny()
        retired_candidates = list(U.objects.filter(username__iexact="admin").exclude(pk=owner.pk)[:2])
        if len(retired_candidates) > 1:
            _deny()
        legacy = retired_candidates[0] if retired_candidates else None
        if legacy is not None and (legacy.username != "admin" or legacy.is_active or legacy.is_staff
                                   or legacy.is_superuser or legacy.has_usable_password() or legacy.email
                                   or legacy.groups.exists() or legacy.user_permissions.exists()):
            _deny()
        if owner.username != "arthexis":
            owner.username = "arthexis"
            owner.save(update_fields=("username",))
            _event(Authority(owner.pk, state.epoch), "owner.rename", "instance", local=True)
        if legacy is None:
            legacy = U(username="admin", is_active=False, is_staff=False, is_superuser=False)
            legacy.set_unusable_password()
            legacy.save()
            _event(Authority(owner.pk, state.epoch), "owner.legacy_reserved", "instance", local=True)
        return owner
