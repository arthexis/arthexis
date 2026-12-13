"""Reconstruct the frozen predecessor schema only in a disposable test source."""
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


def legacy_card_models():
    call_command("migrate", "ocpp", "0027", verbosity=0, interactive=False)
    call_command("migrate", "energy", "0003", verbosity=0, interactive=False)
    call_command("migrate", "cards", "0004", verbosity=0, interactive=False)
    loader = MigrationExecutor(connection).loader
    state = loader.project_state([("cards", "0004_cardcredential_auto_learned"),
                                  ("energy", "0003_customeraccount_ocpp_id_tag"),
                                  ("ocpp", "0027_ocpp_permissiveness_defaults")])
    return (state.apps.get_model("cards", "CardCredential"),
            state.apps.get_model("cards", "AuthorizationAttempt"))
