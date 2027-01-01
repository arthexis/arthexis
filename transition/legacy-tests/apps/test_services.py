from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.configuration.models import Record
from apps.configuration.services import (
    create_definition, create_record, publish_draft, read_record, review_draft, update_record,
)
from apps.governance.models import Delegation, ExternalAccount, GovernanceEvent, OwnerState
from apps.governance.services import (
    GovernanceConflict, authorize, bootstrap_owner, grant_task,
    link_account, recover_owner_locally, revoke_account, revoke_task, migrate_gway_operator_association,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def identities(django_user_model):
    owner = django_user_model.objects.create_superuser(username="primary")
    peer = django_user_model.objects.create_superuser(username="secondary")
    delegate = django_user_model.objects.create_user(username="delegate")
    bootstrap_owner(actor=owner)
    return owner, peer, delegate


def _record(owner):
    doc = {"schema_version": 1, "kind": "record", "fields": [
        {"id": "name", "type": "string", "required": True},
    ]}
    draft = create_definition(key="work", document=doc, actor=owner)
    draft = review_draft(definition_id=draft.pk, expected_version=1, actor=owner)
    revision = publish_draft(
        definition_id=draft.pk, expected_version=draft.version, actor=owner,
    )
    return create_record(revision_id=revision.pk, values={"name": "old"}, relations={}, actor=owner)


def _grant(owner, delegate, record, operation="configuration.record.update"):
    return grant_task(
        actor=owner, recipient_id=delegate.pk, task="task-one",
        capabilities=[{"operation": operation, "resource": f"record:{record.pk}"}],
        expires_at=timezone.now() + timedelta(hours=1),
    )


def test_only_designated_owner_and_exact_delegation(identities):
    owner, peer, delegate = identities
    record = _record(owner)
    other = create_record(
        revision_id=record.revision_id, values={"name": "other"}, relations={}, actor=owner,
    )
    grant = _grant(owner, delegate, record)
    with pytest.raises(PermissionDenied):
        bootstrap_owner(actor=peer)
    for actor, pk, kwargs in (
        (peer, record.pk, {}),
        (delegate, record.pk, {}),
        (delegate, other.pk, {"delegation_id": grant.pk, "task": grant.task}),
        (delegate, record.pk, {"delegation_id": grant.pk, "task": "wrong"}),
    ):
        with pytest.raises(PermissionDenied):
            update_record(
                actor=actor, record_id=pk, expected_version=1,
                values={"name": "denied"}, relations={}, **kwargs,
            )
    updated = update_record(
        actor=delegate, record_id=record.pk, expected_version=1,
        values={"name": "allowed"}, relations={}, delegation_id=grant.pk, task=grant.task,
    )
    assert updated.values == {"name": "allowed"}
    event = GovernanceEvent.objects.get(operation="configuration.record.update", delegation=grant)
    assert event.actor_id == delegate.pk and event.resource == f"record:{record.pk}"
    assert Record.objects.get(pk=other.pk).values == {"name": "other"}
    with pytest.raises(PermissionDenied):
        review_draft(definition_id=record.definition_id, expected_version=3, actor=delegate)


def test_revocation_and_owner_epoch(identities):
    owner, peer, delegate = identities
    record = _record(owner)
    grant = _grant(owner, delegate, record)
    revoke_task(actor=owner, delegation_id=grant.pk, expected_version=1)
    with pytest.raises(GovernanceConflict):
        revoke_task(actor=owner, delegation_id=grant.pk, expected_version=1)
    def check(g):
        return authorize(
            actor=delegate, operation="configuration.record.update",
            resource=f"record:{record.pk}", delegation_id=g.pk, task=g.task,
        )
    with pytest.raises(PermissionDenied):
        check(grant)
    grant = _grant(owner, delegate, record)
    assert check(grant).owner_epoch == 1
    recover_owner_locally(owner_id=peer.pk, expected_epoch=1)
    with pytest.raises(PermissionDenied):
        check(grant)
    with pytest.raises(PermissionDenied):
        authorize(actor=owner, operation="configuration.record.read", resource=f"record:{record.pk}")
    with pytest.raises(GovernanceConflict):
        recover_owner_locally(owner_id=owner.pk, expected_epoch=1)
    assert authorize(actor=peer, operation="configuration.record.read",
                     resource=f"record:{record.pk}").owner_epoch == 2


def test_expiry_live_recipient_and_no_scope_escalation(identities):
    owner, peer, delegate = identities
    record = _record(owner)
    grant = _grant(owner, delegate, record)
    for cap in (
        {"operation": "node.exec", "resource": f"record:{record.pk}"},
        {"operation": "configuration.record.update", "resource": "*"},
        {"operation": "configuration.review", "resource": f"record:{record.pk}"},
    ):
        with pytest.raises(ValueError):
            grant_task(actor=owner, recipient_id=delegate.pk, task="task-two",
                       capabilities=[cap], expires_at=timezone.now() + timedelta(hours=1))
    with pytest.raises(PermissionDenied):
        _grant(delegate, delegate, record)
    with pytest.raises(PermissionDenied):
        _grant(owner, peer, record)
    delegate.is_active = False
    delegate.save(update_fields=("is_active",))
    delegate.is_active = True  # stale authenticated object is insufficient
    with pytest.raises(PermissionDenied):
        authorize(actor=delegate, operation="configuration.record.update",
                  resource=f"record:{record.pk}", delegation_id=grant.pk, task=grant.task)


def test_audit_rolls_back_with_invalid_record_update(identities):
    owner, _, delegate = identities
    record = _record(owner)
    grant = _grant(owner, delegate, record)
    with pytest.raises(ConfigurationError):
        update_record(
            actor=delegate, record_id=record.pk, expected_version=1,
            values={"name": 1}, relations={}, delegation_id=grant.pk, task=grant.task,
        )
    assert not GovernanceEvent.objects.filter(operation="configuration.record.update").exists()
    assert Record.objects.get(pk=record.pk).version == 1


def test_account_reference_is_not_provider_grant(identities):
    owner, _, delegate = identities
    ref = uuid4()
    account = link_account(actor=owner, provider="github", subject="12345", credential_ref=ref)
    assert account.credential_ref == ref
    with pytest.raises(ValueError):
        link_account(actor=owner, provider="github", subject="other", credential_ref="not-a-uuid")
    with pytest.raises(PermissionDenied):
        link_account(actor=delegate, provider="github", subject="other")
    revoke_account(actor=owner, account_id=account.pk, expected_version=1)
    assert ExternalAccount.objects.get(pk=account.pk).revoked_at is not None


def test_read_scope_and_relation_mutation_denial(identities):
    owner, _, delegate = identities
    record = _record(owner)
    grant = _grant(owner, delegate, record, "configuration.record.read")
    assert read_record(
        actor=delegate, record_id=record.pk, delegation_id=grant.pk, task=grant.task,
    )["values"] == {"name": "old"}
    with pytest.raises(PermissionDenied):
        update_record(
            actor=delegate, record_id=record.pk, expected_version=1,
            values={"name": "bad"}, relations={}, delegation_id=grant.pk, task=grant.task,
        )
    edit = _grant(owner, delegate, record)
    with pytest.raises(PermissionDenied):
        update_record(
            actor=delegate, record_id=record.pk, expected_version=1,
            values={"name": "bad"}, relations={"other": 999}, delegation_id=edit.pk, task=edit.task,
        )
    assert Record.objects.get(pk=record.pk).version == 1


def test_uninitialized_instance_denies_configuration(django_user_model):
    owner = django_user_model.objects.create_superuser(username="not-selected")
    with pytest.raises(PermissionDenied):
        create_definition(
            key="work", document={"schema_version": 1, "kind": "record", "fields": []},
            actor=owner,
        )


def test_expired_grant_and_demoted_owner_fail_closed(identities, monkeypatch):
    owner, _, delegate = identities
    record = _record(owner)
    grant = _grant(owner, delegate, record)
    now = timezone.now()
    with monkeypatch.context() as patch:
        patch.setattr(timezone, "now", lambda: now + timedelta(hours=2))
        with pytest.raises(PermissionDenied):
            authorize(
                actor=delegate, operation="configuration.record.update",
                resource=f"record:{record.pk}", delegation_id=grant.pk, task=grant.task,
            )
    owner.is_superuser = False
    owner.save(update_fields=("is_superuser",))
    with pytest.raises(PermissionDenied):
        authorize(
            actor=delegate, operation="configuration.record.update",
            resource=f"record:{record.pk}", delegation_id=grant.pk, task=grant.task,
        )


def test_local_recovery_has_distinct_attribution(identities):
    owner, peer, _ = identities
    recover_owner_locally(owner_id=peer.pk, expected_epoch=1)
    event = GovernanceEvent.objects.get(operation="owner.local_recovery")
    assert event.origin == "local_operator"
    assert event.actor_id == peer.pk
    assert event.resource == f"previous-owner:{owner.pk}"


def test_recovery_invalidates_unpublished_reviews(identities):
    owner, peer, _ = identities
    doc = {"schema_version": 1, "kind": "record", "fields": []}
    draft = create_definition(key="reviewed", document=doc, actor=owner)
    reviewed = review_draft(definition_id=draft.pk, expected_version=1, actor=owner)
    recover_owner_locally(owner_id=peer.pk, expected_epoch=1)
    reviewed.refresh_from_db()
    assert reviewed.reviewed_by_id is None
    assert reviewed.reviewed_digest == ""
    assert reviewed.version == 3
    with pytest.raises(ConfigurationError):
        publish_draft(
            definition_id=reviewed.pk, expected_version=reviewed.version, actor=peer,
        )
    approved = review_draft(
        definition_id=reviewed.pk, expected_version=reviewed.version, actor=peer,
    )
    revision = publish_draft(
        definition_id=approved.pk, expected_version=approved.version, actor=peer,
    )
    assert revision.published_by_id == peer.pk


def test_gway_migration_is_owner_version_fenced_and_preserves_history(identities):
    owner, peer, delegate = identities
    original_ref = uuid4()
    old = link_account(actor=owner, provider="gway-remote", subject="a" * 24,
                       credential_ref=original_ref)
    unrelated = link_account(actor=owner, provider="github", subject="github-account")
    recorded = link_account(actor=owner, provider="gway-remote", subject="c" * 24)
    revoke_account(actor=owner, account_id=recorded.pk, expected_version=1)
    before = list(GovernanceEvent.objects.values_list("pk", flat=True))
    params = dict(account_id=old.pk, expected_epoch=1, expected_version=1,
                  replacement_subject="b" * 24)
    for actor in (peer, delegate):
        with pytest.raises(PermissionDenied):
            migrate_gway_operator_association(actor=actor, **params)
    for overrides in ({"expected_epoch": 2}, {"expected_version": 2},
                      {"account_id": unrelated.pk}, {"replacement_subject": old.subject},
                      {"replacement_subject": recorded.subject}):
        with pytest.raises(GovernanceConflict):
            migrate_gway_operator_association(actor=owner, **{**params, **overrides})
    with pytest.raises(ValueError):
        migrate_gway_operator_association(actor=owner, **{**params, "replacement_subject": "invalid"})
    assert list(GovernanceEvent.objects.values_list("pk", flat=True)) == before
    replacement = migrate_gway_operator_association(actor=owner, **params)
    old.refresh_from_db()
    unrelated.refresh_from_db()
    assert old.revoked_at is not None and old.version == 2
    assert old.credential_ref == original_ref
    assert unrelated.revoked_at is None
    assert replacement.owner_epoch == 1 and replacement.credential_ref is None
    assert replacement.subject == "b" * 24
    assert OwnerState.objects.get(pk=1).owner_id == owner.pk
    assert OwnerState.objects.get(pk=1).epoch == 1
    assert Delegation.objects.count() == 0
    events = GovernanceEvent.objects.exclude(pk__in=before).order_by("pk")
    assert list(events.values_list("operation", "resource")) == [
        ("account.link", f"account:{replacement.pk}"),
        ("account.revoke", f"account:{old.pk}"),
        ("account.gway_operator_migration", f"account:{replacement.pk}"),
    ]
    assert list(events.values_list("actor_id", "owner_epoch", "origin")) == [
        (owner.pk, 1, "authenticated"), (owner.pk, 1, "authenticated"),
        (owner.pk, 1, "authenticated")]
    with pytest.raises(GovernanceConflict):
        migrate_gway_operator_association(actor=owner, **params)
    with pytest.raises(GovernanceConflict):
        migrate_gway_operator_association(actor=owner, account_id=replacement.pk,
                                         expected_epoch=1, expected_version=1,
                                         replacement_subject="d"*24)


def test_gway_migration_browser_requires_owner_csrf_and_confirmation(identities):
    from django.test import Client
    from django.urls import reverse

    owner, peer, _ = identities
    old = link_account(actor=owner, provider="gway-remote", subject="a" * 24)
    url = reverse("admin:gway-account-rotation")
    client = Client(enforce_csrf_checks=True)
    client.force_login(owner)
    page = client.get(url)
    assert page.status_code == 200 and "no-store" in page["Cache-Control"]
    assert b"Replacement public root" in page.content
    assert b"sudo gway-remote bearer issue --days 30" in page.content
    assert b"Current owner-associated public ID" in page.content
    assert b"Exceptional one-time association mismatch" in page.content
    assert ExternalAccount.objects.count() == 1
    data = dict(account_id=old.pk, expected_epoch=1, expected_version=1,
                replacement_subject="b" * 24)
    assert client.post(url, {**data, "confirmed": "on"}).status_code == 403
    csrf = client.cookies["csrftoken"].value
    assert client.post(url, data, HTTP_X_CSRFTOKEN=csrf).status_code == 400
    assert ExternalAccount.objects.count() == 1
    client.force_login(peer)
    assert client.get(url).status_code == 403
    client.force_login(owner)
    client.get(url)
    csrf = client.cookies["csrftoken"].value
    assert client.post(url, {**data, "confirmed": "on"}, HTTP_X_CSRFTOKEN=csrf).status_code == 302
    assert ExternalAccount.objects.filter(revoked_at__isnull=True, subject="b" * 24).exists()
    assert ExternalAccount.objects.filter(pk=old.pk, revoked_at__isnull=False).exists()

    assert b"The one-time compatibility migration is complete." in client.get(url).content
    assert b"Migrate association once" not in client.get(url).content
