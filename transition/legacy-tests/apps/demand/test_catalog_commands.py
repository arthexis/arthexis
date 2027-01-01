"""Exercise the three owner-local catalog commands used by the sync script."""
import json
from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.governance.models import GovernanceEvent
from tests.apps.demand.test_repository_deployment import historical_failure as historical_failure


@pytest.mark.django_db
@pytest.mark.parametrize("kind", ["activity", "deployment", "runtime"])
def test_catalog_command_admission_and_audit(kind, historical_failure, monkeypatch):
    owner, receipt = historical_failure
    command = "repository_" + kind
    owner_args = ["--owner-id", str(owner.pk)]
    with pytest.raises(CommandError, match="confirmation required"):
        call_command(command, *owner_args, "--owner-epoch", "1")
    confirmed = [*owner_args, "--confirm-local-operator"]
    monkeypatch.setattr("sys.stdin", StringIO("[]"))
    with pytest.raises(CommandError, match=f"unauthorized repository {kind}"):
        call_command(command, *confirmed, "--owner-epoch", "2")
    audit = GovernanceEvent.objects.filter(operation=f"repository.{kind}.cli", resource="catalog")
    assert not audit.exists()
    flags = [*confirmed, "--owner-epoch", "1"]
    if kind == "activity":
        flags.append("--manifest")
        expected = {"owner_epoch": 1, "repositories": [], "activity_repositories": []}
    else:
        with pytest.raises(CommandError, match="unrecognized arguments"):
            call_command(command, *flags, "--manifest")
        rows = [receipt] if kind == "deployment" else []
        monkeypatch.setattr("sys.stdin", StringIO(json.dumps(rows)))
        expected = {"receipts": 1, "created": 1} if rows else {"created": 0}
    output = StringIO()
    call_command(command, *flags, stdout=output)
    assert json.loads(output.getvalue()) == expected
    assert audit.get().actor_id == owner.pk
