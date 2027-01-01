"""Read-only Workbench evidence for the historical chronology."""

from django.contrib import admin

from arthexis.admin_evidence import EvidenceAdmin

from .models import Bitacora, BitacoraArticle, BitacoraEditReceipt, BitacoraEntry, Source


@admin.register(Bitacora)
class BitacoraAdmin(EvidenceAdmin):
    list_display = ("name", "published")
    list_filter = ("published",)
    search_fields = ("name", "slug")


@admin.register(BitacoraEntry)
class BitacoraEntryAdmin(EvidenceAdmin):
    list_display = ("title", "bitacora", "start", "end", "precision", "published")
    list_filter = ("bitacora", "precision", "published", "context")
    search_fields = ("title", "summary", "slug", "bitacora__name")


@admin.register(BitacoraArticle)
class BitacoraArticleAdmin(EvidenceAdmin):
    list_display = ("entry", "revision")


@admin.register(Source)
class BitacoraSourceAdmin(EvidenceAdmin):
    search_fields = ("url",)
    list_display = ("url",)


@admin.register(BitacoraEditReceipt)
class BitacoraEditReceiptAdmin(EvidenceAdmin):
    list_display = ("bitacora_slug", "entry_slug", "actor", "created")
