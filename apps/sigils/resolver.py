"""Resolve explicitly bound typed sigils; no model reflection or interpolation."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from django.core.exceptions import PermissionDenied

from apps.configuration.codec import ConfigurationError, canonical_json
from apps.configuration.schema import scalar

from .models import SigilRoot

PART = r"[A-Za-z][A-Za-z0-9_-]{0,79}"
REFERENCE = re.compile(r"\[(" + PART + r")(?:\." + PART + r"){1,3}\]")
MAX_HOPS = 16
MAX_BINDINGS = 128


class SigilError(ConfigurationError):
    """Sanitized failure without source values or protected references."""

    def __init__(self, code):
        self.code = code
        super().__init__(f"Sigil resolution failed: {code}.")


@dataclass(frozen=True)
class Binding:
    """Trusted domain-provided scalar or explicit alias, with source revision."""

    kind: str
    source_revision: str
    value: object = field(default=None, repr=False)
    reference: str | None = None
    sensitive: bool = False
    visible: bool = True  # presentation hint only; never a permission


@dataclass(frozen=True)
class Scope:
    """Construct only from trusted domain data, never deserialize caller grants."""

    roots: Mapping[str, str]
    bindings: Mapping[str, Binding]
    allowed: frozenset[str] | None = None


@dataclass(frozen=True)
class Evidence:
    reference: str
    root_id: int
    context_type: str
    source_revision: str


@dataclass(frozen=True)
class Resolution:
    kind: str
    value: object
    provenance: tuple[Evidence, ...]


def _parse(reference):
    if type(reference) is not str or len(reference) > 324:
        raise SigilError("invalid_reference")
    match = REFERENCE.fullmatch(reference)
    if match is None:
        raise SigilError("invalid_reference")
    return match.group(1)


def _scalar(kind, value):
    try:
        return scalar(kind, value)
    except ConfigurationError as exc:
        raise SigilError("invalid_type") from exc


def _check_actor(actor):
    if not actor.is_authenticated or not actor.is_active:
        raise SigilError("unavailable")
    from apps.governance.models import OwnerState
    from apps.governance.services import authorize

    owner = actor.is_superuser
    if OwnerState.objects.filter(pk=1).exists():
        try:
            authorize(actor=actor, operation="sigils.resolve", resource="sigils")
        except PermissionDenied as exc:
            raise SigilError("unavailable") from exc
        owner = True
    return owner


def resolve(reference, *, actor, scope, expected_kind=None):
    """Resolve a scalar through bounded aliases; authorize every hop."""
    owner = _check_actor(actor)
    if not owner and (
        scope.allowed is None or not actor.has_perm("sigils.view_sigilroot")
    ):
        raise SigilError("unavailable")
    if len(scope.bindings) > MAX_BINDINGS or len(scope.roots) > MAX_BINDINGS:
        raise SigilError("scope_limit")
    seen = set()
    evidence = []
    kind = expected_kind
    current = reference
    for _ in range(MAX_HOPS):
        prefix = _parse(current)
        if scope.allowed is not None and current not in scope.allowed:
            raise SigilError("unavailable")
        binding = scope.bindings.get(current)
        context_type = scope.roots.get(prefix)
        if not isinstance(binding, Binding) or not context_type:
            raise SigilError("unavailable")
        root = SigilRoot.objects.filter(
            prefix=prefix, context_type=context_type, active=True
        ).first()
        if root is None or (not owner and not root.user_safe):
            raise SigilError("unavailable")
        # This increment does not resolve secrets even for the owner.
        if binding.sensitive:
            raise SigilError("unavailable")
        if current in seen:
            raise SigilError("cycle")
        seen.add(current)
        if (
            type(binding.source_revision) is not str
            or not binding.source_revision
            or len(binding.source_revision) > 160
            or type(binding.kind) is not str
        ):
            raise SigilError("invalid_binding")
        if kind is not None and kind != binding.kind:
            raise SigilError("invalid_type")
        kind = binding.kind
        evidence.append(Evidence(current, root.pk, root.context_type, binding.source_revision))
        if binding.reference is None:
            return Resolution(kind, _scalar(kind, binding.value), tuple(evidence))
        if binding.value is not None:
            raise SigilError("invalid_binding")
        current = binding.reference
    raise SigilError("depth_limit")


def preview(reference, *, actor, scope, expected_kind=None):
    """Return typed resolution evidence or a sanitized failure, with no effects."""
    try:
        result = resolve(reference, actor=actor, scope=scope, expected_kind=expected_kind)
    except SigilError as exc:
        return {"ok": False, "error": exc.code}
    return {
        "ok": True,
        "kind": result.kind,
        "value": result.value,
        "provenance": [
            {
                "reference": item.reference,
                "root_id": item.root_id,
                "context_type": item.context_type,
                "source_revision": item.source_revision,
            }
            for item in result.provenance
        ],
    }


def resolve_inputs(arguments, *, parameter_types, actor, scope):
    """Validate exact typed parameters and resolve explicit references atomically.

    Parameter types and scope are supplied by the trusted action adapter. No
    action is dispatched here; the caller must still authorize the exact effect.
    """
    _check_actor(actor)
    if type(arguments) is not dict or len(arguments) > 128:
        raise SigilError("invalid_arguments")
    if arguments.keys() != parameter_types.keys():
        raise SigilError("invalid_arguments")
    try:
        canonical_json(arguments)
    except ConfigurationError as exc:
        raise SigilError("invalid_arguments") from exc
    resolved = {}
    for name in sorted(arguments):
        entry = arguments[name]
        kind = parameter_types[name]
        if type(entry) is not dict:
            raise SigilError("invalid_arguments")
        if entry.keys() == {"sigil"}:
            resolved[name] = resolve(
                entry["sigil"], actor=actor, scope=scope, expected_kind=kind
            )
        elif entry.keys() == {"literal"}:
            value = _scalar(kind, entry["literal"])
            resolved[name] = Resolution(kind, value, ())
        else:
            raise SigilError("invalid_arguments")
        value = resolved[name].value
        if type(value) is str and REFERENCE.search(value):
            raise SigilError("unresolved_reference")
    return resolved
