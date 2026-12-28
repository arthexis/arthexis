"""Owner-only native lists. Editing is routed through the same services as MCP."""
from collections import Counter
from urllib.parse import parse_qs, urlencode

from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import F, OuterRef, Subquery
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse
from django.utils.html import format_html

from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict, local_operation

from . import editor, reading
from .almanac import almanac, coverage
from .feed import edition
from .forms import DayForm
from .models import Article, DayReview, Edition, Revision
from .writing import edit_article


def state_for(request):
    if not hasattr(request, "_annual_owner"):
        user = request.user
        request._annual_owner = (
            OwnerState.objects.filter(owner=user).first()
            if user.is_active and user.is_superuser and user.is_staff else None
        )
    return request._annual_owner


def articles_link(day):
    return format_html('<a href="{}?edition__day__exact={}">Artículos</a>',
                       reverse("admin:annual_article_changelist"), day.isoformat())


class OwnerAdmin(admin.ModelAdmin):
    actions = None
    list_per_page = 31

    def has_module_permission(self, request):
        return bool(state_for(request))

    def has_view_permission(self, request, obj=None):
        return bool(state_for(request))

    def has_change_permission(self, request, obj=None):
        return False

    def get_urls(self):
        name = "annual_" + self.opts.model_name + "_edit"
        return [path("<str:object_id>/edit/", self.admin_site.admin_view(self.edit),
                     name=name), *super().get_urls()]

    def change_view(self, request, object_id, form_url="", extra_context=None):
        if request.method != "GET" or not self.has_view_permission(request):
            raise PermissionDenied
        url = reverse("admin:annual_" + self.opts.model_name + "_edit", args=[object_id])
        return redirect(url + ("?" + request.GET.urlencode() if request.GET else ""))


    def has_delete_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False

    def history_view(self, request, *args, **kwargs):
        raise Http404

    def form_view(self, request, *args, **kwargs):
        raise NotImplementedError

    def edit(self, request, object_id=None, variant=False):
        if not self.has_view_permission(request):
            raise PermissionDenied
        context = {**self.admin_site.each_context(request), "opts": self.opts}
        try:
            if request.method == "POST":
                with local_operation(actor=request.user, operation="annual.edit", resource="annual"):
                    state = OwnerState.objects.get()
                    if state.owner_id != request.user.pk or state.epoch != state_for(request).epoch:
                        raise PermissionDenied
                    return self.form_view(request, state, context, object_id, variant)
            return self.form_view(request, state_for(request), context, object_id, variant)
        except GovernanceConflict:
            return render(request, "admin/annual/conflict.html", context, status=409)


class Density(admin.SimpleListFilter):
    title = "Cobertura de noticias"
    parameter_name = "densidad"

    def lookups(self, request, model_admin):
        return [("solo", "Solo Diario Oficial"), ("dos", "Dos contando DOF"),
                ("pocas", "Menos de dos"), ("sin", "Sin guía y menos de dos")]

    def queryset(self, request, queryset):
        if test := self.predicate(self.value()):
            return queryset.filter(pk__in=[k for k, v in request.density.items() if test(v)])

    @staticmethod
    def predicate(value):
        return {
            "solo": lambda r: r["dof"] and not r["otras"],
            "dos": lambda r: r["dof"] == r["otras"] == 1,
            "pocas": lambda r: r["noticias"] < 2,
            "sin": lambda r: r["noticias"] < 2 and not r["guia_diaria"],
        }.get(value)


class Progress(admin.SimpleListFilter):
    title = "Estado de lectura"
    parameter_name = "lectura"

    def lookups(self, request, model_admin):
        return DayReview.STATES

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(pk__in=[k for k in request.density
                if request.progress.get(k, "pending") == self.value()])


@admin.register(Edition)
class EditionAdmin(OwnerAdmin):
    ordering = ("day",)
    date_hierarchy = "day"
    list_filter = (Progress, Density)
    list_display = ("day", "links")

    def changelist_view(self, request, extra_context=None):
        if not self.has_view_permission(request):
            raise PermissionDenied
        request.density = {r["fecha"]: r for r in coverage(edition(), almanac())}
        request.progress = {d.isoformat(): s for d, s in reading.scoped(
            state_for(request)).values_list("edition_id", "status")}
        counts = Counter(request.progress.get(k, "pending") for k in request.density)
        title = "1967 · " + " · ".join(f"{label} {counts[key]}" for key, label in DayReview.STATES)
        return super().changelist_view(request, {"title": title})

    def get_list_display(self, request):
        def metric(label, key):
            @admin.display(description=label)
            def value(obj):
                return request.density[obj.day.isoformat()][key]
            value.__name__ = key
            return value

        @admin.display(description="Lectura")
        def status(obj):
            return dict(DayReview.STATES)[request.progress.get(obj.day.isoformat(), "pending")]

        @admin.display(description="Guía · Efemérides · Nacimientos · Cine · Eventos")
        def sections(obj):
            row = request.density[obj.day.isoformat()]
            return " · ".join(str(row[k]) for k in (
                "guia_diaria", "efemerides", "nacimientos", "peliculas", "en_curso"))

        return ("day", status, metric("Noticias", "noticias"), metric("DOF", "dof"),
                metric("Otras", "otras"), sections, "links")

    @admin.display(description="Consultar")
    def links(self, obj):
        return format_html('<a href="/1967?fecha={}">Periódico</a> · {}',
                           obj.day.strftime("%m-%d"), articles_link(obj.day))

    def form_view(self, request, state, context, object_id, variant):
        if not object_id:
            raise Http404
        try:
            issue = get_object_or_404(Edition, pk=object_id)
        except ValidationError as exc:
            raise Http404 from exc
        if object_id != issue.day.isoformat():
            raise Http404
        filters = parse_qs(request.GET.get("_changelist_filters", ""))
        query = urlencode(filters, doseq=True)
        back = reverse("admin:annual_edition_changelist") + ("?" + query if query else "")
        current = reading.progress(state, object_id)
        form = DayForm(request.POST if request.method == "POST" else None,
                       initial={**current, "expected": current["version"]})
        if form.is_valid():
            reading.mark_day(state, object_id, **form.cleaned_data)
            messages.success(request, "Progreso guardado. La edición no cambió.")
            if "next" in request.POST:
                done = reading.scoped(state).exclude(status="pending").values("edition_id")
                pending = Edition.objects.exclude(pk__in=done).exclude(pk=issue.pk).order_by("day")
                predicate = Density.predicate(filters.get("densidad", [""])[0])
                if predicate:
                    pending = pending.filter(pk__in=[r["fecha"] for r in coverage(edition(), almanac())
                                                     if predicate(r)])
                for key in ("day__gte", "day__lt"):
                    if key in filters:
                        try:
                            pending = pending.filter(**{key: filters[key][0]})
                        except ValidationError as exc:
                            raise Http404 from exc
                following = pending.filter(day__gt=issue.day).first() or pending.first()
                if following:
                    url = reverse("admin:annual_edition_edit", args=[following.pk])
                    return redirect(url + ("?" + urlencode({"_changelist_filters": query}) if query else ""))
            return redirect(back)
        key = object_id[5:]
        public = edition()
        context.update(title="Revisión · " + object_id, back=back, issue=object_id, form=form, links=self.links(issue),
                       articles=public["days"][key], density=next(
                           r for r in coverage(public, almanac()) if r["fecha"] == object_id))
        return render(request, "admin/annual/day.html", context)


class Publication(admin.SimpleListFilter):
    title = "Estado editorial"
    parameter_name = "estado"

    def lookups(self, request, model_admin):
        return [("draft", "Borrador"), ("live", "Publicado"), ("private", "Campaña privada")]

    def queryset(self, request, queryset):
        if self.value() == "draft":
            return queryset.filter(version__gt=F("published"))
        if self.value() == "live":
            return queryset.filter(published__gt=0)
        if self.value() == "private":
            return queryset.exclude(campaign=None)


class Section(admin.SimpleListFilter):
    title = "Sección"
    parameter_name = "seccion"

    def lookups(self, request, model_admin):
        return [(c, c) for c in model_admin.get_queryset(request).order_by(
            "section").values_list("section", flat=True).distinct() if c]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(section=self.value())


@admin.register(Article)
class ArticleAdmin(OwnerAdmin):
    ordering = ("edition", "pk")
    date_hierarchy = "edition__day"
    list_filter = (Publication, Section)
    list_display = ("headline", "edition_id", "section", "destination", "version", "published")

    @admin.display(description="Titular")
    def headline(self, obj):
        return obj.headline

    @admin.display(description="Sección")
    def section(self, obj):
        return obj.section

    search_fields = ("headline", "credit", "writer")
    search_help_text = "Titular, autor editorial o firma de la fuente"

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {"title": "Artículos y variantes · 1967"})

    change_list_template = "admin/annual/list.html"

    def get_queryset(self, request):
        state = state_for(request)
        if not state:
            return Article.objects.none()
        latest = Revision.objects.filter(article_id=OuterRef("pk"), number=OuterRef("version"))
        return editor.visible(state).select_related("campaign").annotate(
            headline=Subquery(latest.values("title")[:1]),
            section=Subquery(latest.values("category__name")[:1]),
            writer=Subquery(latest.values("author__username")[:1]),
            credit=Subquery(latest.values("provenance")[:1]),
        )

    @admin.display(description="Destino")
    def destination(self, obj):
        return obj.campaign.name if obj.campaign_id else "Historia"

    def get_urls(self):
        return [path("new/", self.admin_site.admin_view(self.edit), name="annual_article_new"),
                path("<int:pk>/variant/", self.admin_site.admin_view(self.variant),
                     name="annual_article_variant"), *super().get_urls()]

    def variant(self, request, pk):
        return self.edit(request, str(pk), variant=True)

    def form_view(self, request, state, context, object_id, variant):
        return edit_article(request, state, context, object_id, variant)
