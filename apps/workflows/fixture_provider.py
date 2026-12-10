"""Only simulated provider. No network, subprocess, or credential access."""

from django.db import transaction

from .action_registry import expected_result, specification
from .models import FixtureReceipt


def execute(intent, fence):
    """One simulated effect, persisted in a separate transaction.

    Called only after durable dispatch admission. Duplicate invocation IDs
    cannot create another receipt; observation, not execute, is recovery.
    """
    spec = specification(intent.action, intent.action_version)
    if spec.provider != intent.provider:
        raise ValueError("Fixture provider identity mismatch.")
    result = expected_result(spec, intent.inputs)
    with transaction.atomic():
        return FixtureReceipt.objects.create(
            invocation_id=intent.invocation_id, provider=intent.provider,
            approval_digest=intent.approval_digest, action=intent.action,
            action_version=intent.action_version, fence=fence, **result,
        )


def observe(invocation_id):
    """Return only existing durable evidence; never launch anything."""
    return FixtureReceipt.objects.filter(invocation_id=invocation_id).first()
