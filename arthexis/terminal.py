"""Read-only fictional catalogue, never included in the public historical feed."""
from django.contrib.auth.views import LoginView, LogoutView
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.cache import add_never_cache_headers
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe
from django.views.decorators.vary import vary_on_cookie

from django.db import transaction

from apps.annual.bitacoras import article_url, reader_complete
from apps.annual.feed import public_revisions
from apps.annual.models import SubscriberBitacora, SubscriberEntry, TerminalAbility, TerminalDossier
from apps.annual.subscriber_forms import SubscriberBitacoraForm, SubscriberEntryForm
from arthexis.password_recovery import within_budget
from arthexis.public_web import public_view
from arthexis.request_logging import client_ip


def reader_can_view(user):
    return bool(user.is_authenticated and user.is_active)


def visible_dossiers(user):
    """Never expose drafts, unpublished historical identities or private lore to anonymous readers."""
    if not reader_can_view(user):
        return TerminalDossier.objects.none()
    return TerminalDossier.objects.filter(published=True, bitacora__published=True)


class TerminalLoginView(LoginView):
    template_name = "base/annual/terminal_login.html"
    next_page = reverse_lazy("terminal-profile")
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        # Share the existing password-login budget, rather than introduce another
        # independent route for attempts against the same account credentials.
        if not within_budget(client_ip(request), scope="login", limit=10, total=120):
            return HttpResponse("Demasiados intentos. Inténtalo más tarde.", status=429)
        return super().post(request, *args, **kwargs)


terminal_login = public_view(TerminalLoginView.as_view())
terminal_logout = public_view(LogoutView.as_view(next_page=reverse_lazy("annual-bitacoras")))


@public_view
@require_safe
@never_cache
@vary_on_cookie
def siddhi_library(request, siddhi=None):
    if not reader_can_view(request.user):
        raise Http404
    classes = dict(TerminalAbility.CLASSIFICATIONS)
    if siddhi is not None and siddhi not in classes:
        raise Http404
    variants = TerminalAbility.objects.filter(dossier__in=visible_dossiers(request.user)).select_related(
        "dossier__bitacora"
    ).order_by("level", "dossier__bitacora__name", "name")
    if siddhi:
        variants = variants.filter(siddhi=siddhi)
    groups = {n: [] for n in range(1, 6)}
    for variant in variants:
        groups[variant.level].append(variant)
    response = render(request, "base/annual/terminal_library.html", {
        "classes": classes.items(), "siddhi": siddhi, "classification": classes.get(siddhi),
        "groups": groups.items(),
    })
    add_never_cache_headers(response)
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Referrer-Policy"] = "no-referrer"
    return response


def _private_page(request, template, context):
    response = render(request, template, context)
    add_never_cache_headers(response)
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Referrer-Policy"] = "no-referrer"
    return response


@public_view
@require_http_methods(["GET", "HEAD", "POST"])
@never_cache
@vary_on_cookie
def subscriber_profile(request):
    if not reader_can_view(request.user):
        return redirect(reverse("terminal-login") + "?next=" + reverse("terminal-profile"))
    log = SubscriberBitacora.objects.filter(owner=request.user).first()
    form = SubscriberBitacoraForm(request.POST if request.method == "POST" else None, instance=log)
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        saved.owner = request.user
        saved.save()
        return redirect("terminal-profile")
    return _private_page(request, "base/annual/subscriber_profile.html", {
        "log": log, "form": form, "entries": log.entries.all() if log else (),
    })


@public_view
@require_http_methods(["GET", "HEAD", "POST"])
@never_cache
@vary_on_cookie
def subscriber_entry(request, pk=None):
    if not reader_can_view(request.user):
        raise Http404
    log = get_object_or_404(SubscriberBitacora, owner=request.user)
    entry = get_object_or_404(log.entries, pk=pk) if pk is not None else None
    form = SubscriberEntryForm(request.POST if request.method == "POST" else None, instance=entry)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            saved = form.save(commit=False)
            saved.bitacora = log
            saved.save()
            form.save_m2m()
        return redirect("terminal-profile")
    return _private_page(request, "base/annual/subscriber_entry.html", {"form": form, "entry": entry})


@public_view
@require_safe
@never_cache
@vary_on_cookie
def subscriber_bitacora(request, slug):
    if not reader_can_view(request.user):
        raise Http404
    log = get_object_or_404(SubscriberBitacora, slug=slug, owner__is_active=True)
    entries = list(log.entries.all())
    complete = reader_complete()
    for entry in entries:
        revisions = entry.revisions.filter(pk__in=public_revisions().values("pk")).select_related("article") if complete else ()
        entry.links = [{"title": row.title, "date": row.article.edition_id, "url": article_url(row)} for row in revisions]
    return _private_page(request, "base/annual/subscriber_bitacora.html", {
        "log": log, "entries": entries, "is_owner": log.owner_id == request.user.pk,
    })
