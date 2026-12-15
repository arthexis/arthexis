from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.demand import product_operations, strategic_links as links, strategy
from apps.demand.models import Issue, Repository, StrategicAcceptance, StrategicRevision
from apps.governance.services import GovernanceConflict
from tests.apps.demand.test_changes import _line, _link, observe, payload, setup
from tests.apps.demand.test_strategy import _args

pytestmark = pytest.mark.django_db


def _hierarchy(owner):
    root = strategy.revise(**_args(owner, "initiative", "initiative"))
    investment = strategy.revise(**_args(owner, "investment", "investment", root["item_id"]))
    first = strategy.revise(**_args(owner, "first", "feature", investment["item_id"]))
    second = strategy.revise(**_args(owner, "second", "feature", investment["item_id"]))
    return first, second


def _replace(owner, key, entries, expected=0, **kwargs):
    return links.replace(actor=owner, key=key, revision=1, expected_link_revision=expected,
                         links=entries, reason="Reviewed work association", command_id=uuid4(), **kwargs)


def _entry(kind, pk):
    return {"kind": kind, "target_id": pk}


def _verify(observation):
    return [{"criterion": 0, "kind": "pull_observation", "evidence_id": observation.pk, "check": "ci", "reason": "Owner reviewed test outcome"}]


def _accept(owner, key, observation, link_revision=1):
    args = dict(actor=owner, key=key, revision=1, link_revision=link_revision, verifications=_verify(observation))
    preview = links.acceptance_preview(**args)
    return links.accept(**args, expected_digest=preview["evidence_digest"], command_id=uuid4())


def test_shared_work_partial_delivery_and_exact_acceptance(setup, monkeypatch):
    owner, _, package = setup
    first, second = _hierarchy(owner)
    merged = observe(owner, payload())
    pending = observe(owner, payload(repo=22, external_id=102, state="open"))
    repository = Repository.objects.get(external_id=11)
    issue = Issue.objects.create(provider=repository.provider, external_id=902, repository=repository,
        number=902, title="Closed work", state="closed", remote_updated_at=timezone.now(),
        payload_digest="e"*64, observed_at=timezone.now())
    line = _line(setup)
    _link(setup, line, merged.pull)
    common = [_entry("slice", line.pk), _entry("pull", merged.pull_id), _entry("pull_observation", merged.pk),
              _entry("issue", issue.pk), _entry("demand", package.demand_id), _entry("package", package.pk)]
    one = _replace(owner, "first", common + [_entry("pull", pending.pull_id)])
    second_links = _replace(owner, "second", common)
    assert one["link_set_id"] != second_links["link_set_id"]
    query = {"kind": "pull", "target_id": merged.pull_id, "include_history": False, "after_id": 0, "limit": 1}
    shared = product_operations.call(actor=owner, operation="arthexis_strategy_references", arguments=query)
    assert shared["native_identity_count"] == 1 and shared["current_reference_count"] == 2
    aggregate = product_operations.call(actor=owner, operation="arthexis_strategy_aggregate", arguments={
        "kind": "pull", "item_ids": [first["item_id"], second["item_id"]], "after_id": 0, "limit": 1})
    assert aggregate["unique_count"] == 2 and aggregate["reference_count"] == 3
    assert aggregate["next_cursor"] is not None
    other_page = links.references(actor=owner, **{**query, "after_id": shared["next_cursor"]})
    assert {r["key"] for r in shared["references"] + other_page["references"]} == {"first", "second"}
    assert set(x["target_id"] for x in one["links"] if x["kind"] == "pull") == {merged.pull_id, pending.pull_id}
    view = product_operations.call(actor=owner, operation="arthexis_strategy_delivery",
                                   arguments={"key": "first", "revision": 1, "link_revision": None})
    assert view["implementation"] == "partial" and view["acceptance"] is None
    assert not view["publication_verified"]
    assert links.delivery(actor=owner, key="second", revision=1)["implementation"] == "merged"
    assert links.delivery(actor=owner, key="second", revision=1)["acceptance"] is None
    args = dict(actor=owner, key="second", revision=1, link_revision=1, verifications=_verify(merged))
    preview = links.acceptance_preview(**args)
    with pytest.raises(GovernanceConflict):
        links.accept(**args, expected_digest="0"*64, command_id=uuid4())
    accepted = links.accept(**args, expected_digest=preview["evidence_digest"], command_id=uuid4())
    assert links.delivery(actor=owner, key="second", revision=1)["acceptance_current"]
    assert links.delivery(actor=owner, key="first", revision=1)["acceptance"] is None
    assert StrategicAcceptance.objects.count() == 1
    replacement = _replace(owner, "second", [], expected=1)
    assert replacement["number"] == 2
    assert links.references(actor=owner, **query)["current_reference_count"] == 1
    historic_refs = links.references(actor=owner, **{**query, "include_history": True, "limit": 50})
    assert len(historic_refs["references"]) == 2
    assert sum(r["current"] for r in historic_refs["references"]) == 1
    unlinked = observe(owner, payload(repo=22, external_id=103, state="open") | {"number": 2})
    assert links.references(actor=owner, **{**query, "target_id": unlinked.pull_id})["unlinked_current"]
    assert links.inspect(actor=owner, key="second", revision=1, link_revision=1)["link_set"] == second_links
    historic = links.delivery(actor=owner, key="second", revision=1, link_revision=1)
    assert historic["acceptance"] == accepted and not historic["acceptance_current"]
    history = product_operations.call(actor=owner, operation="arthexis_strategy_acceptance_history", arguments={
        "key": "second", "revision": 1, "link_revision": 1, "after_id": 0, "limit": 20})
    assert history["acceptances"][0]["acceptance_id"] == accepted["acceptance_id"]
    assert not history["acceptances"][0]["current"]
    detail = product_operations.call(actor=owner, operation="arthexis_strategy_acceptance_detail",
                                     arguments={"acceptance_id": accepted["acceptance_id"]})
    assert detail == {"acceptance": accepted, "current": False}
    restored = _replace(owner, "second", common, expected=2)
    assert restored["number"] == 3 and restored["links"] == second_links["links"]
    assert links.delivery(actor=owner, key="second", revision=1)["acceptance"] is None
    assert links.delivery(actor=owner, key="second", revision=1)["acceptance"] is None


def test_prerequisites_and_stale_evidence(setup, monkeypatch, django_user_model):
    owner, _, _ = setup
    first, second = _hierarchy(owner)
    observation = observe(owner, payload())
    common = [_entry("pull", observation.pull_id), _entry("pull_observation", observation.pk)]
    first_pk = StrategicRevision.objects.get(item_id=first["item_id"]).pk
    second_pk = StrategicRevision.objects.get(item_id=second["item_id"]).pk
    _replace(owner, "first", common)
    _replace(owner, "second", common + [_entry("prerequisite", first_pk)])
    with pytest.raises(ConfigurationError):
        _replace(owner, "first", common + [_entry("prerequisite", second_pk)], expected=1)
    with pytest.raises(ConfigurationError):
        _accept(owner, "second", observation)
    _accept(owner, "first", observation)
    _accept(owner, "second", observation)
    assert links.delivery(actor=owner, key="second", revision=1)["acceptance_current"]
    other = django_user_model.objects.create_superuser(username="not-owner")
    with pytest.raises(PermissionDenied):
        links.delivery(actor=other, key="first", revision=1)
    now = timezone.now()
    monkeypatch.setattr(timezone, "now", lambda: now + timedelta(minutes=16))
    stale = links.delivery(actor=owner, key="second", revision=1)
    assert stale["acceptance"] and not stale["acceptance_current"]
    assert stale["implementation"] == "not_verified"
    with pytest.raises(ConfigurationError):
        _accept(owner, "first", observation)


def test_acceptance_refresh_includes_prerequisite_live_work(setup):
    from apps.demand import github_work, work_admission
    from tests.apps.demand.test_github_work import row, snapshot

    owner, _, _ = setup
    first, second = _hierarchy(owner)
    repo = Repository.objects.create(provider=github_work.PROVIDER, external_id=101,
                                     name="fixture/live", enabled=False, status="inventory-only")
    closed = row("closed", 30)

    def capture(issue, ticket=None):
        doc = snapshot(repo, [issue])
        doc["refresh_id"] = ticket
        return github_work.reconcile(actor=owner, repository_id=101, document=doc)

    capture(closed)
    observation = observe(owner, payload())
    common = [_entry("pull", observation.pull_id), _entry("pull_observation", observation.pk)]
    first_pk = StrategicRevision.objects.get(item_id=first["item_id"]).pk
    issue = Issue.objects.get(repository=repo)
    command = uuid4()
    ticket = github_work.request_refresh(actor=owner, repository_id=repo.pk,
                                         key=f"dispatch:{command}", issues=[issue.external_id])
    capture(closed, ticket)
    links.replace(actor=owner, key="first", revision=1, expected_link_revision=0,
                  links=common + [_entry("issue", issue.pk)], reason="Reviewed work", command_id=command)
    _replace(owner, "second", common + [_entry("prerequisite", first_pk)])

    args = dict(actor=owner, key="first", revision=1, link_revision=1, verifications=_verify(observation))
    preview_id = uuid4()
    with pytest.raises(github_work.WorkRefreshPending):
        links.acceptance_preview(**args, command_id=preview_id)
    capture(closed, github_work.scope(actor=owner, repository_id=101)["refresh_id"])
    preview = links.acceptance_preview(**args, command_id=preview_id)
    command = uuid4()
    capture(closed, github_work.request_refresh(actor=owner, repository_id=repo.pk,
             key=f"dispatch:{command}", issues=[issue.external_id]))
    accepted = links.accept(**args, expected_digest=preview["evidence_digest"], command_id=command)
    assert accepted["evidence"]["github_work"]
    assert repo.pk in work_admission.acceptance_scope("second", 1, 1)

    second_args = {**args, "key": "second", "command_id": uuid4()}
    with pytest.raises(github_work.WorkRefreshPending):
        links.acceptance_preview(**second_args)
    capture(row("open", 10), github_work.scope(actor=owner, repository_id=101)["refresh_id"])
    with pytest.raises(ConfigurationError, match="Prerequisite has no current"):
        links.acceptance_preview(**second_args)
    assert not links.delivery(actor=owner, key="first", revision=1)["acceptance_current"]
    assert StrategicAcceptance.objects.count() == 1
