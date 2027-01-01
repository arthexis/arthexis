"""Synthetic assertions evaluated under each release's own manage.py shell."""
from django.contrib.auth.models import User, Permission, Group
from apps.annual.models import SubscriberBitacora, EditorialReceipt, BitacoraEditReceipt
from apps.annual.feed import public_revisions
from apps.governance import operator_sessions
from apps.governance.services import bootstrap_owner, link_account

principal = "a" * 24
if legacy:
    from apps.integrations.drive_provider import invoke
    from apps.events.models import EventEnvelope

    for status in ("pending", "pending", "private-sentinel"):
        EventEnvelope.objects.create(event_type="private-event", producer="fixture",
                                     payload={"text": "private-body"}, delivery_status=status)

    owner = User.objects.create_superuser(username="editor")
    state = bootstrap_owner(actor=owner)
    account = link_account(actor=owner, provider="gway-remote", subject=principal)
    operator_sessions.enroll(account_id=account.pk, expected_epoch=state.epoch,
                             expected_version=account.version)
    reader = User.objects.create_user(username="reader", is_active=False)
    reader.user_permissions.add(Permission.objects.get(codename="view_user", content_type__app_label="auth"))
    retired = Permission.objects.get(codename="view_eventenvelope", content_type__app_label="events")
    reader.user_permissions.add(retired)
    group = Group.objects.create(name="fixture")
    group.permissions.add(retired, Permission.objects.get(codename="view_user", content_type__app_label="auth"))
    reader.groups.add(group)
    SubscriberBitacora.objects.create(owner=reader, name="Fixture", summary="Private example")
else:
    from apps.annual.publications import invoke

    reader = User.objects.get(username="reader")
    assert not reader.is_active and reader.user_permissions.get().codename == "view_user"
    group = reader.groups.get(name="fixture")
    assert group.permissions.get().codename == "view_user"
    assert SubscriberBitacora.objects.get(owner=reader).summary == "Private example"


def call(name, **arguments):
    return invoke(name="arthexis_drive_annual_" + name, principal=principal,
                  scope="execute", arguments=arguments)


first = call("draft", command_id="10000000-0000-4000-8000-000000000001", day="1967-08-03",
             article=None, expected=0, copy=dict(title="Nota", body="Laboratorio", place="Lugar",
             category="Prueba", provenance="Sintética", sources=["https://example.org/a"]))
second = call("bitacora_edit", command_id="10000000-0000-4000-8000-000000000002",
              bitacora="sample", entry="", expected="", review="Cotejo",
              copy=dict(title="Personaje", summary="Cronología", published=False))
assert first["receipt"] == EditorialReceipt.objects.get().pk == 1
assert second["receipt"] == BitacoraEditReceipt.objects.get().pk == 1
assert public_revisions().order_by().values("article__edition_id").distinct().count() == 365
