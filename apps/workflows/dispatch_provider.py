"""Independent simulated provider ledger. No network, scheduler or real effects."""

from django.db import connection, transaction
from django.db.models import F

from apps.configuration.codec import ConfigurationError, digest
from .action_registry import specification, validate_inputs
from .dispatch_contract import ACTIONS, DEPLOYMENT_PROVIDER, destination_policy, identity
from .models import DispatchFixtureGate, DispatchFixtureJob, DispatchFixtureReceipt, Execution

ACTIVE = ("accepted", "running")
TERMINAL = ("succeeded", "failed")


def _lock():
    # First statement is a write, avoiding SQLite read-to-write upgrade races.
    if DispatchFixtureGate.objects.filter(pk=1).update(serial=F("serial") + 1) == 0:
        DispatchFixtureGate.objects.create(pk=1, serial=1)


def _intent_digest(intent):
    return digest({"invocation": str(intent.invocation_id), "approval": intent.approval_digest,
                   "action": intent.action, "version": intent.action_version,
                   "provider": intent.provider, "inputs": intent.inputs})


def _occupied(destination):
    # An invalid terminal-looking tail is not proof that capacity was released.
    # Bound verification; exhaustion fails closed instead of inventing capacity.
    jobs = DispatchFixtureJob.objects.filter(destination=destination, admitted=True).order_by("-pk")
    for index, job in enumerate(jobs.iterator(chunk_size=64)):
        if index >= 1024:
            return True
        execution = Execution.objects.select_related("intent").filter(
            intent__invocation_id=job.invocation_id,
        ).first()
        receipt = observe(job.invocation_id)
        if execution is None or receipt is None or receipt.state not in TERMINAL:
            return True
        evidence = verified_evidence(execution, receipt)
        if evidence is None or evidence["status"] not in TERMINAL:
            return True
    return False


def _deployment_permits(intent):
    from apps.deployments.adapter import provider_permits

    return provider_permits(intent)


def execute(intent, fence):
    """Independent admission after committed local possible-delivery boundary."""
    if connection.in_atomic_block or not connection.get_autocommit():
        raise ValueError("Fixture requires independent commit.")
    if type(fence) is not int or fence < 1:
        raise ValueError("Invalid fence.")
    with transaction.atomic():
        _lock()
        row = Execution.objects.select_related("intent").filter(
            intent_id=intent.pk, fence=fence, state__in=("dispatching", "uncertain"),
            history__reason="possible-delivery", history__fence=fence,
        ).first()
        if row is None:
            raise ValueError("Committed dispatch admission unavailable.")
        intent = row.intent
        spec = specification(intent.action, intent.action_version)
        if spec.provider not in ACTIONS.values() or spec.provider != intent.provider or spec.effect != intent.effect:
            raise ValueError("Fixture provider identity mismatch.")
        inputs = validate_inputs(spec, intent.inputs)
        mode, permitted = destination_policy(intent.provider, inputs["destination"])
        key = identity(intent.provider, inputs)
        if DispatchFixtureJob.objects.filter(invocation_id=intent.invocation_id).exists():
            raise ValueError("Invocation already observed; reconcile only.")
        reason = "admitted"
        if not permitted:
            reason = "provider-denied"
        elif intent.provider == DEPLOYMENT_PROVIDER and not _deployment_permits(intent):
            reason = "provider-scope"
        elif DispatchFixtureJob.objects.filter(identity_digest=key, admitted=True).exists():
            reason = "duplicate-assignment"
        elif _occupied(inputs["destination"]):
            reason = "provider-capacity"
        admitted = reason == "admitted"
        job = DispatchFixtureJob.objects.create(
            invocation_id=intent.invocation_id, identity_digest=key,
            intent_digest=_intent_digest(intent), provider=intent.provider,
            destination=inputs["destination"], mode=mode, fence=fence, admitted=admitted,
        )
        return DispatchFixtureReceipt.objects.create(
            job=job, sequence=1, state="accepted" if admitted else "failed", reason=reason,
        )


def observe(invocation_id):
    """Only existing provider evidence; does not reserve or launch."""
    return DispatchFixtureReceipt.objects.filter(job__invocation_id=invocation_id).select_related("job").order_by("-sequence").first()


def advance_fixture(*, invocation_id, expected_sequence, state, heartbeat=False):
    """Trusted test driver, not a product operation or exposed capability.

    Simulates a provider-side report; never launches another execution.
    """
    if type(expected_sequence) is not int or expected_sequence < 1 or type(heartbeat) is not bool:
        raise ValueError("Invalid fixture report.")
    with transaction.atomic():
        _lock()
        prior = observe(invocation_id)
        if prior is None or prior.sequence != expected_sequence or prior.sequence >= 1024 or not prior.job.admitted:
            raise ValueError("No current admitted fixture job.")
        if heartbeat:
            valid = prior.state == state == "running"
        else:
            valid = (prior.state == "accepted" and state in ("running", "failed")
                     or prior.state == "running" and state in TERMINAL)
        if not valid:
            raise ValueError("Invalid fixture state transition.")
        return DispatchFixtureReceipt.objects.create(
            job=prior.job, sequence=prior.sequence + 1, state=state,
            reason="heartbeat" if heartbeat else "provider-report", heartbeat=heartbeat,
        )


def verified_evidence(execution, receipt):
    """Validate independent provider identity, sequence and typed receipt."""
    if receipt is None:
        return None
    intent = execution.intent
    try:
        job = receipt.job
        mode, permitted = destination_policy(intent.provider, intent.inputs["destination"])
        if (job.invocation_id != intent.invocation_id or job.intent_digest != _intent_digest(intent)
                or job.identity_digest != identity(intent.provider, intent.inputs)
                or job.provider != intent.provider or job.destination != intent.inputs["destination"]
                or job.mode != mode or type(job.fence) is not int or job.fence != execution.fence
                or type(receipt.sequence) is not int or receipt.sequence < 1
                or type(receipt.heartbeat) is not bool):
            return None
        # Verify full bounded provider history, including no missing receipts.
        rows = list(job.receipts.order_by("sequence").values("sequence", "state", "reason", "heartbeat")[:1025])
        if len(rows) != receipt.sequence or len(rows) > 1024:
            return None
        previous = None
        for index, row in enumerate(rows, start=1):
            state, reason, heartbeat = row["state"], row["reason"], row["heartbeat"]
            if row["sequence"] != index:
                return None
            if index == 1:
                valid = (not heartbeat and (
                    (job.admitted and permitted and state == "accepted" and reason == "admitted")
                    or (not job.admitted and state == "failed" and (
                        (not permitted and reason == "provider-denied")
                        or (permitted and reason in ("duplicate-assignment", "provider-capacity"))
                        or (permitted and intent.provider == DEPLOYMENT_PROVIDER and reason == "provider-scope")
                    ))))
            elif heartbeat:
                valid = previous == state == "running" and reason == "heartbeat"
            else:
                valid = reason == "provider-report" and (
                    previous == "accepted" and state in ("running", "failed")
                    or previous == "running" and state in TERMINAL)
            if not valid:
                return None
            previous = state
        if (previous != receipt.state or rows[-1]["reason"] != receipt.reason
                or rows[-1]["heartbeat"] != receipt.heartbeat):
            return None
        return {
            "invocation_id": str(job.invocation_id), "provider": job.provider,
            "destination": job.destination, "mode": job.mode, "fence": job.fence,
            "identity_digest": job.identity_digest, "intent_digest": job.intent_digest,
            "provider_sequence": receipt.sequence, "status": receipt.state,
            "admitted": job.admitted, "reason": receipt.reason, "heartbeat": receipt.heartbeat,
            "deployment_verified": False,
        }
    except (AttributeError, ConfigurationError, ValueError, TypeError, KeyError):
        return None
