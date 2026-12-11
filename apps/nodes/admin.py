from django.contrib import admin

from arthexis.admin_evidence import EvidenceAdmin

from apps.nodes.models import Node, NodeLink


@admin.register(Node)
class NodeAdmin(EvidenceAdmin):
    list_display = ("identifier", "display_name", "role", "active")
    list_filter = ("role", "active")
    search_fields = ("identifier", "display_name")


@admin.register(NodeLink)
class NodeLinkAdmin(EvidenceAdmin):
    list_display = ("source", "target", "relation", "created_at")
    list_filter = ("relation",)
