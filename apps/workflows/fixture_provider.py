"""Only simulated provider. No network, subprocess, or credential access."""

from django.db import connection, transaction

from .action_registry import expected_result, specification
from .models import ActionIntent, Execution, FixtureReceipt
from .dispatch_contract import ACTIONS


def execute(intent, fence):
    """One simulated effect, persisted in a separate transaction.

    Called only after durable dispatch admission. Duplicate invocation IDs
    cannot create another receipt; observation, not execute, is recovery.
    """
    if connection.in_atomic_block or not connection.get_autocommit():
        raise ValueError("Fixture requires committed dispatch admission.")
    if type(fence) is not int or fence < 1:
        raise ValueError("Invalid fixture fence.")
    stored = ActionIntent.objects.get(pk=intent.pk)
    if stored.provider in ACTIONS.values():
        from . import dispatch_provider

        return dispatch_provider.execute(stored, fence)
    with transaction.atomic():
        # Read the immutable stored intent, not a mutable caller model object.
        execution = Execution.objects.select_related("intent").filter(
            intent_id=intent.pk, fence=fence, state__in=("dispatching", "uncertain"),
            history__reason="possible-delivery", history__fence=fence,
        ).first()
        if execution is None:
            raise ValueError("Committed dispatch admission unavailable.")
        intent = execution.intent
        spec = specification(intent.action, intent.action_version)
        if spec.provider != intent.provider or spec.effect != intent.effect:
            raise ValueError("Fixture provider identity mismatch.")
        result = expected_result(spec, intent.inputs)
        return FixtureReceipt.objects.create(
            invocation_id=intent.invocation_id, provider=intent.provider,
            approval_digest=intent.approval_digest, action=intent.action,
            action_version=intent.action_version, fence=fence, **result,
        )


def observe(invocation_id):
    """Return only existing durable evidence; never launch anything."""
    return FixtureReceipt.objects.filter(invocation_id=invocation_id).first()
