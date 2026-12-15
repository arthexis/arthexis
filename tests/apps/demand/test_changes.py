"""Source-owned PR snapshots and package review, no live API access."""

from copy import deepcopy
from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration import services as config
from apps.configuration.codec import ConfigurationError, canonical_json
from apps.demand import changes, services as demand
from apps.demand.change_fixtures import FixturePull
from apps.demand.models import Package, PackageDecision, PullObservation, PullRequest
from apps.events.models import EventEnvelope
from apps.governance.services import bootstrap_owner, recover_owner_locally

pytestmark = pytest.mark.django_db
HEAD = "a" * 40
BASE = "b" * 40


@pytest.fixture
def setup(django_user_model):
    owner = django_user_model.objects.create_superuser(username="package-owner")
    bootstrap_owner(actor=owner)
    demand.register_repository(actor=owner, external_id=11, name="example/one")
    demand.register_repository(actor=owner, external_id=22, name="example/two")
    draft = config.create_definition(actor=owner, key="change",
        document={"schema_version": 1, "kind": "record", "fields": []})
    draft = config.review_draft(actor=owner, definition_id=draft.pk, expected_version=1)
    revision = config.publish_draft(actor=owner, definition_id=draft.pk, expected_version=draft.version)
    item = demand.create_demand(actor=owner, record_id=_record(owner, revision).pk, kind="request")
    package = changes.create_package(actor=owner, demand_id=item.pk, record_id=_record(owner, revision).pk)
    return owner, revision, package


def _record(owner, revision):
    return config.create_record(actor=owner, revision_id=revision.pk, values={}, relations={})


def payload(*, repo=11, external_id=101, stamp=None, state="merged", head=HEAD, base=BASE):
    stamp = stamp or timezone.now() - timedelta(seconds=2)
    return {
        "repository_id": repo, "id": external_id, "number": 1,
        "head": head, "base": base, "state": state,
        "merge_commit": "c" * 40 if state == "merged" else None,
        "observed_at": stamp.isoformat().replace("+00:00", "Z"),
        "complete": True, "protection": "satisfied", "required_checks": ["ci"],
        "required_reviews": 1,
        "checks": [{"name": "ci", "head": head, "base": base, "conclusion": "success"}],
        "reviews": [{"reviewer_id": 501, "head": head, "base": base, "decision": "approved"}],
    }


def observe(owner, data, delivery=None):
    return changes.observe_pull(actor=owner, source=FixturePull(delivery or uuid4(), canonical_json(data)))


def _line(setup):
    owner, revision, package = setup
    package.refresh_from_db()
    return changes.add_line(actor=owner, package_id=package.pk, expected_version=package.version,
                            record_id=_record(owner, revision).pk)


def _link(setup, line, pull):
    owner, _, package = setup
    package.refresh_from_db()
    return changes.link_pull(actor=owner, package_id=package.pk, expected_version=package.version,
                             line_id=line.pk, pull_id=pull.pk)


def _preview(setup):
    owner, _, package = setup
    return changes.preview(actor=owner, package_id=package.pk)


def _review(setup):
    owner, _, package = setup
    view = _preview(setup)
    return changes.review(actor=owner, package_id=package.pk, expected_version=view["version"],
                          approval_digest=view["approval_digest"])


def _accept(setup):
    owner, _, package = setup
    package.refresh_from_db()
    return changes.accept(actor=owner, package_id=package.pk, expected_version=package.version)


def test_cross_repo_many_to_many_explicit_acceptance(setup):
    owner, _, package = setup
    one = observe(owner, payload()).pull
    two = observe(owner, payload(repo=22, external_id=102)).pull
    first, second = _line(setup), _line(setup)
    for line in (first, second):
        for pull in (one, two):
            _link(setup, line, pull)
    view = _preview(setup)
    assert view["merged"] and not view["blockers"] and view["decision"] is None
    with pytest.raises(demand.DemandConflict):
        _accept(setup)
    review = _review(setup)
    assert review.kind == "reviewed" and _preview(setup)["decision_current"]
    accepted = _accept(setup)
    assert accepted.kind == "accepted" and _preview(setup)["decision_current"]
    assert accepted.evidence_digest == review.evidence_digest
    assert package.demand.record.version == 1
    assert PackageDecision.objects.count() == 2
    assert EventEnvelope.objects.filter(event_type="change.package.decision").count() == 2
    with pytest.raises(ConfigurationError):
        PackageDecision.objects.filter(pk=review.pk).update(kind="accepted")


def test_merge_is_not_local_acceptance_and_revision_change_invalidates(setup):
    owner, _, _ = setup
    old = payload(state="open")
    first = observe(owner, old).pull
    _link(setup, _line(setup), first)
    _review(setup)
    with pytest.raises(demand.DemandConflict):
        _accept(setup)
    new = payload(head="d" * 40, base="e" * 40, stamp=timezone.now()-timedelta(seconds=1))
    observe(owner, new)
    assert not _preview(setup)["decision_current"]
    with pytest.raises(demand.DemandConflict):
        _accept(setup)
    _review(setup)
    assert _accept(setup).kind == "accepted"


@pytest.mark.parametrize("defect", ["missing", "failed", "incomplete", "stale", "native", "review", "head", "base"])
def test_blocked_evidence(setup, defect):
    owner, _, _ = setup
    p = payload()
    if defect == "missing":
        p["checks"] = []
    elif defect == "failed":
        p["checks"][0]["conclusion"] = "failure"
    elif defect == "incomplete":
        p["complete"] = False
    elif defect == "stale":
        p = payload(stamp=timezone.now()-timedelta(minutes=16))
    elif defect == "native":
        p["protection"] = "blocked"
    elif defect == "review":
        p["reviews"][0]["decision"] = "changes_requested"
    elif defect == "head":
        p["checks"][0]["head"] = "d" * 40
    else:
        p["reviews"][0]["base"] = "d" * 40
    _link(setup, _line(setup), observe(owner, p).pull)
    assert _preview(setup)["blockers"]
    with pytest.raises(demand.DemandConflict):
        _review(setup)
    assert not PackageDecision.objects.exists()


def test_duplicate_older_conflict_and_scope_revocation(setup):
    owner, _, _ = setup
    p = payload()
    key = uuid4()
    receipt = observe(owner, p, key)
    assert observe(owner, p, key).pk == receipt.pk
    changed = deepcopy(p)
    changed["complete"] = False
    with pytest.raises(demand.DemandConflict):
        observe(owner, changed, key)
    _link(setup, _line(setup), receipt.pull)
    _review(setup)
    older = payload(stamp=timezone.now()-timedelta(minutes=20))
    assert observe(owner, older).result == "older"
    assert _preview(setup)["decision_current"]
    assert observe(owner, changed).result == "conflict"
    assert not _preview(setup)["decision_current"]
    assert observe(owner, p).result == "duplicate"
    assert _preview(setup)["blockers"]
    observe(owner, payload(stamp=timezone.now()-timedelta(seconds=1)))
    _review(setup)
    demand.disable_repository(actor=owner, external_id=11, expected_version=1)
    assert not _preview(setup)["decision_current"]
    with pytest.raises(demand.DemandConflict):
        _accept(setup)
    assert PullRequest.objects.count() == 1 and PullObservation.objects.count() == 5


def test_owner_epoch_and_transactional_rollback(setup, django_user_model, monkeypatch):
    owner, _, package = setup
    _link(setup, _line(setup), observe(owner, payload()).pull)
    before = _preview(setup)["version"]
    def fail(**kwargs):
        raise RuntimeError("outbox failure")
    with monkeypatch.context() as patch:
        patch.setattr(changes, "publish", fail)
        with pytest.raises(RuntimeError):
            _review(setup)
    assert Package.objects.get(pk=package.pk).version == before
    assert not PackageDecision.objects.exists()
    _review(setup)
    new_owner = django_user_model.objects.create_superuser(username="replacement")
    recover_owner_locally(owner_id=new_owner.pk, expected_epoch=1)
    with pytest.raises(PermissionDenied):
        _preview(setup)
    replacement = (new_owner, setup[1], package)
    assert not _preview(replacement)["decision_current"]
    with pytest.raises(demand.DemandConflict):
        _accept(replacement)
    _review(replacement)
    assert _accept(replacement).owner_epoch == 2


def test_pull_identity_and_fixture_schema_fail_closed(setup):
    owner, _, _ = setup
    observe(owner, payload())
    with pytest.raises(demand.DemandConflict):
        observe(owner, payload(external_id=102))
    with pytest.raises(demand.DemandConflict):
        observe(owner, payload(repo=22))
    with pytest.raises(ConfigurationError):
        observe(owner, payload(stamp=timezone.now()+timedelta(minutes=5)))
    p = payload()
    p["reviews"].append(p["reviews"][0])
    with pytest.raises(ConfigurationError):
        observe(owner, p)
    assert PullObservation.objects.count() == 1


def test_record_classification_is_symmetric(setup):
    owner, _, package = setup
    line = _line(setup)
    for record_id in (package.record_id, line.record_id):
        with pytest.raises(demand.DemandConflict):
            demand.create_demand(actor=owner, record_id=record_id, kind="request")


def test_projection_cannot_substitute_another_pull_observation(setup):
    owner, _, _ = setup
    one = observe(owner, payload()).pull
    two = observe(owner, payload(repo=22, external_id=102))
    _link(setup, _line(setup), one)
    _review(setup)
    # Deliberate corruption of a disposable mutable projection.
    PullRequest.objects.filter(pk=one.pk).update(latest=two)
    with pytest.raises(demand.DemandConflict):
        _accept(setup)
    assert PackageDecision.objects.count() == 1


def test_compact_live_work_never_grants_fixture_link_or_package_authority(setup):
    from apps.demand import github_work
    from apps.demand.models import Issue, IssueLink, PackagePull, Repository
    from tests.apps.demand.test_github_work import row, pull, snapshot

    owner, _, package = setup
    repo = Repository.objects.create(provider=github_work.PROVIDER, external_id=101,
                                     name="fixture/live", enabled=True, status="inventory-only")
    github_work.reconcile(actor=owner, repository_id=101, document=snapshot(repo, [row("open", 30)], [pull()]))
    issue = Issue.objects.get(repository=repo)
    identity = PullRequest.objects.get(repository=repo)
    line = _line(setup)
    package.refresh_from_db()
    previous = package.version
    with pytest.raises(demand.DemandConflict, match="authenticated work adapter"):
        demand.link_issue(actor=owner, demand_id=package.demand_id, issue_id=issue.pk)
    with pytest.raises(demand.DemandConflict, match="authenticated work adapter"):
        _link(setup, line, identity)
    package.refresh_from_db()
    assert package.version == previous
    assert not IssueLink.objects.filter(issue=issue).exists()
    assert not PackagePull.objects.filter(pull=identity).exists()
    assert identity.latest_id is None
