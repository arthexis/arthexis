"""Native records are inspectable, never a generic lifecycle mutation path."""

from django.contrib import admin


class EvidenceAdmin(admin.ModelAdmin):
    """Deny all generic writes, including bulk deletion and inline edits."""

    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
