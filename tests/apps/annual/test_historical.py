"""The daily reader observes signed historical revisions only."""

from django.core.management import call_command
import pytest

from apps.annual.feed import edition
from apps.annual.updates import updates
from tests.apps.governance.test_operator_sessions import enrolled
from tests.apps.integrations.test_drive_fixture import call
from tests.apps.integrations.test_drive_provider import provider
from tests.apps.integrations.test_historical_provider import COPY, DAY, draft, lab, publish, target


@pytest.mark.django_db
def test_reader_and_reseed_preserve_reviewed_history(lab):
    # A full local year is needed to exercise the actual reader instead of its
    # bundled fallback. The only new article is a synthetic fixture.
    call_command("seed_annual")
    owner = provider()
    before = edition()
    first = call(owner, "annual_draft", draft())
    record = call(owner, "annual_read", target(first))
    assert edition() == before
    call(owner, "annual_publish", publish(record))
    anchors = {}
    page = edition(anchors=anchors)
    story = page["days"][DAY[5:]][-1]
    assert story["title"] == COPY["title"]
    assert story["refs"] == COPY["sources"]
    assert "review" not in story and "provenance" not in story
    fragment = anchors[DAY[5:]][-1]
    assert fragment == f"nota-{first['article']}"
    assert any(item.fragment == fragment and not item.imported for item in updates())
    # The next unsigned revision cannot replace the approved article on reseed.
    call(owner, "annual_draft", {**draft(), "article": first["article"], "expected": 1,
                                 "copy": {**COPY, "title": "Pendiente"}})
    call_command("seed_annual")
    assert edition() == page
