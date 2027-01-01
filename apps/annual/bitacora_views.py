"""Explicit Workbench forms, not generic ModelAdmin writes."""
from uuid import uuid4

from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_http_methods

from apps.configuration.codec import ConfigurationError
from apps.governance.services import GovernanceConflict, authorize
from arthexis.admin_site import render_operation

from . import bitacora_editor as editor
from .feed import public_revisions
from .models import Bitacora, BitacoraEntry


class LogForm(forms.Form):
    slug = forms.SlugField(label="Identificador", max_length=80)
    title = forms.CharField(label="Personaje", max_length=180)
    summary = forms.CharField(label="Resumen", max_length=6000, widget=forms.Textarea(attrs={"rows": 4}))
    published = forms.BooleanField(label="Visible al público", required=False)
    review = forms.CharField(label="Nota de revisión (fundamento del cambio)", max_length=400,
                             widget=forms.Textarea(attrs={"rows": 2}))
    expected = forms.CharField(max_length=64, required=False, widget=forms.HiddenInput)
    command_id = forms.UUIDField(widget=forms.HiddenInput)


class EntryForm(LogForm):
    slug = forms.SlugField(label="Identificador", max_length=100)
    title = forms.CharField(label="Título del evento", max_length=180)
    start = forms.DateField(label="Fecha inicial", input_formats=["%Y-%m-%d"],
                            widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    end = forms.DateField(label="Fecha final", input_formats=["%Y-%m-%d"],
                          widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    precision = forms.ChoiceField(label="Precisión", choices=BitacoraEntry.PRECISIONS)
    place = forms.CharField(label="Lugar", max_length=160, required=False)
    source = forms.URLField(label="Fuente HTTPS", max_length=1000, assume_scheme="https")
    evidence = forms.CharField(label="Evidencia documental", max_length=400, widget=forms.Textarea(attrs={"rows": 2}))
    context = forms.BooleanField(label="Hecho contextual", required=False)
    revisions = forms.CharField(label="Revisiones de noticias (IDs separados por comas)", max_length=300,
                                required=False, help_text="Sólo revisiones históricas publicadas y revisadas; máximo 16.")

    def clean_revisions(self):
        value = self.cleaned_data["revisions"].strip()
        try:
            return [int(item.strip()) for item in value.split(",")] if value else []
        except ValueError as exc:
            raise forms.ValidationError("Indica los identificadores numéricos de revisión.") from exc


@require_http_methods(["GET", "HEAD"])
def index(request):
    """List all timelines (including drafts) in the owner Workbench."""
    authorize(actor=request.user, operation="annual.bitacora.read", resource="annual")
    return render_operation(request, "admin/bitacora_editor.html",
                            {"title": "Bitácoras", "logs": Bitacora.objects.all()})


def _revisions(request):
    from datetime import date

    try:
        day = date.fromisoformat(request.GET.get("day", ""))
    except ValueError:
        return []
    if day.year != 1967:
        return []
    return public_revisions().filter(article__edition_id=day).order_by("pk")


@require_http_methods(["GET", "HEAD", "POST"])
def edit_log(request, log_slug=None):
    authorize(actor=request.user, operation="annual.bitacora.read", resource="annual")
    log = get_object_or_404(Bitacora, slug=log_slug) if log_slug else None
    return _form(request, log, None, is_entry=False)


@require_http_methods(["GET", "HEAD", "POST"])
def edit_entry(request, log_slug, entry_slug=None):
    authorize(actor=request.user, operation="annual.bitacora.read", resource="annual")
    log = get_object_or_404(Bitacora, slug=log_slug)
    entry = get_object_or_404(BitacoraEntry, bitacora=log, slug=entry_slug) if entry_slug else None
    return _form(request, log, entry, is_entry=True)


def _form(request, log, entry, *, is_entry):
    form_class = EntryForm if is_entry else LogForm
    existing = entry if is_entry else log
    slug = existing.slug if existing else ""
    initial = {"slug": slug, "command_id": uuid4(), "expected": ""}
    if existing:
        target = editor.read(actor=request.user, bitacora=log.slug, entry=entry.slug if is_entry else "")
        initial.update(target["copy"], expected=target["expected"])
        if is_entry:
            initial["revisions"] = ", ".join(map(str, initial["revisions"]))
    form = form_class(request.POST if request.method == "POST" else None, initial=initial)
    form.fields["slug"].disabled = bool(existing)
    status = 200
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        content = {key: data[key] for key in (editor.COMMON | editor.ENTRY if is_entry else editor.COMMON)}
        if is_entry:
            content.update(start=content["start"].isoformat(), end=content["end"].isoformat())
        try:
            receipt = editor.edit(actor=request.user, binding=None,
                bitacora=log.slug if is_entry else data["slug"], entry=data["slug"] if is_entry else "",
                expected=data["expected"], command_id=str(data["command_id"]), copy=content, review=data["review"])
        except ConfigurationError as exc:
            form.add_error(None, str(exc))
            status = 400
        except GovernanceConflict as exc:
            form.add_error(None, str(exc))
            status = 409
        else:
            messages.success(request, f"Cambio guardado. Recibo {receipt['receipt']}.")
            return redirect("admin:bitacora-edit", log_slug=receipt["bitacora"])
    elif request.method == "POST":
        status = 400
    return render_operation(request, "admin/bitacora_editor.html",
        {"title": "Editar entrada" if is_entry else "Editar bitácora", "form": form,
         "log": log, "is_entry": is_entry, "entry": entry,
         "revisions": _revisions(request) if is_entry else []}, status=status)
