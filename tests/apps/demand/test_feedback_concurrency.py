from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from django.db import connections

from apps.configuration.codec import ConfigurationError
from apps.demand import feedback
from apps.demand.models import FeedbackCohort, FeedbackReceipt
from apps.governance.services import GovernanceConflict
from tests.apps.demand.test_feedback import sample, submit
from tests.apps.deployments.test_plans import setup


@pytest.mark.django_db(transaction=True)
def test_concurrent_intake_quota_and_exact_replay(sample, monkeypatch):
    owner, envelope = sample
    reporter = feedback.FixtureReporter(envelope["product_id"], uuid4(), "telemetry")
    monkeypatch.setattr(feedback, "PRODUCT_DAILY_LIMIT", 1)
    monkeypatch.setattr(feedback, "REPORTER_DAILY_LIMIT", 1)

    def race(events):
        barrier = Barrier(2)

        def worker(event):
            try:
                barrier.wait(timeout=10)
                return ("accepted", submit(reporter, event))
            except GovernanceConflict:
                return ("retry", None)
            except ConfigurationError:
                return ("quota", None)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            return list(executor.map(worker, events))

    other = {**envelope, "event_id": str(uuid4())}
    results = race([envelope, other])
    assert sum(status == "accepted" for status, _ in results) == 1
    assert FeedbackReceipt.objects.count() == FeedbackCohort.objects.count() == 1
    index = next(i for i, (status, _) in enumerate(results) if status == "accepted")
    winner, loser = ([envelope, other][index], [envelope, other][1-index])
    with pytest.raises(ConfigurationError):
        submit(reporter, loser)
    original = results[index][1]
    repeated = race([winner, winner])
    assert all(status in ("accepted", "retry") for status, _ in repeated)
    assert all(result == original for status, result in repeated if status == "accepted")
    assert submit(reporter, winner) == original
    assert FeedbackReceipt.objects.count() == 1
