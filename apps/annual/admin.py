from django.contrib import admin

from .models import Bitacora, BitacoraArticle, BitacoraEntry, Source


@admin.register(Bitacora)
class BitacoraAdmin(admin.ModelAdmin):
    list_display = ("name", "published")
    list_filter = ("published",)
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


class BitacoraArticleInline(admin.TabularInline):
    model = BitacoraArticle
    raw_id_fields = ("revision",)
    extra = 0


@admin.register(BitacoraEntry)
class BitacoraEntryAdmin(admin.ModelAdmin):
    list_display = ("title", "bitacora", "start", "end", "precision", "published")
    list_filter = ("bitacora", "precision", "published", "context")
    search_fields = ("title", "summary", "slug", "bitacora__name")
    raw_id_fields = ("source",)
    prepopulated_fields = {"slug": ("title",)}
    inlines = (BitacoraArticleInline,)



@admin.register(Source)
class BitacoraSourceAdmin(admin.ModelAdmin):
    """Allow the owner to add references without editing immutable source URLs."""

    search_fields = ("url",)
    list_display = ("url",)

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
