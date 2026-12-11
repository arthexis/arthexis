from django.contrib import admin

from arthexis.admin_evidence import EvidenceAdmin

from apps.cards.models import AuthorizationAttempt, CardCredential


@admin.register(CardCredential)
class CardCredentialAdmin(EvidenceAdmin):
    exclude = ("ocpp_id_tag",)
    list_display = ("external_id", "label", "active", "account")
    list_filter = ("active",)
    search_fields = ("external_id", "label")


@admin.register(AuthorizationAttempt)
class AuthorizationAttemptAdmin(EvidenceAdmin):
    exclude = ("presented_id",)
    list_display = ("id", "accepted", "occurred_at")
    list_filter = ("accepted",)
    search_fields = ("reason",)
