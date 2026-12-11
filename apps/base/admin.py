from django.contrib import admin

from arthexis.admin_evidence import EvidenceAdmin

from apps.base.models import SchemaGeneration


@admin.register(SchemaGeneration)
class SchemaGenerationAdmin(EvidenceAdmin):
    list_display = ("generation", "created_at")
    readonly_fields = ("generation", "created_at")


# User/group mutation can delete linked history or change owner credentials and
# authorization outside governed services. The owner's own password change
# remains available through the standard AdminSite password-change endpoint.
from django.contrib.auth.models import Group, User

admin.site.unregister(User)
admin.site.unregister(Group)


@admin.register(User)
class UserEvidenceAdmin(EvidenceAdmin):
    fields = ("username", "is_active", "is_staff", "is_superuser", "last_login", "date_joined")
    list_display = ("username", "is_active", "is_staff", "is_superuser")
    search_fields = ("username",)


@admin.register(Group)
class GroupEvidenceAdmin(EvidenceAdmin):
    list_display = ("name",)
