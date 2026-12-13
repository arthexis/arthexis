from django.apps import apps
from django.contrib import admin
from django.core.management import get_commands

from apps.energy.models import CustomerAccount, EnergyTariff, LedgerEntry
from apps.events import registry
from arthexis.celery import app


def test_legacy_models_have_no_admin_surface():
    for label in ("ocpp", "cards"):
        assert all(not admin.site.is_registered(model)
                   for model in apps.get_app_config(label).get_models())
    for model in (CustomerAccount, EnergyTariff, LedgerEntry):
        assert admin.site.is_registered(model)


def test_no_legacy_management_commands():
    commands = get_commands()
    assert "fleet" not in commands
    assert not any(name.startswith("ocpp_") for name in commands)


def test_no_legacy_celery_tasks_or_startup_subscriber():
    app.autodiscover_tasks(force=True)
    assert not any(name.startswith("ocpp.") for name in app.tasks)
    assert "events.dispatch_pending" in app.tasks
    assert "events.process" in app.tasks
    assert not registry._handlers.get("ocpp.meter_values.received")
