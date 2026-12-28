"""Append-only owner forms, with separate draft and sign-off requests."""
from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from apps.configuration.codec import ConfigurationError
from apps.governance.services import GovernanceConflict

from . import editor
from .forms import DraftForm, PublishForm
from .ribbons import segments


def _preview(copy, alternative):
    def parts(key):
        if not alternative:
            return [{"text": copy[key]}]
        return segments(copy[key], headline=key == "title")

    return {"title": parts("title"), "body": parts("body"), "sources": copy["sources"]}


def edit_article(request, state, context, object_id, variant):
    """Bind identity and destination from the owner-scoped URL, not form inputs."""
    source = None
    if object_id:
        if not object_id.isdecimal() or len(object_id) > 18:
            raise Http404
        source = get_object_or_404(editor.visible(state), pk=object_id)
    article = None if variant else source
    original = article.original_id if article else None
    initial = {"expected": article.version if article else 0}
    if source is None and request.GET.get("day"):
        initial["day"] = request.GET["day"]
    if source:
        if variant:
            if source.campaign_id or not source.published:
                raise Http404
            version = source.published
        else:
            version = source.version
            if "restore" in request.GET:
                number = request.GET["restore"]
                if not number.isdecimal() or len(number) > 9:
                    raise Http404
                version = int(number)
        revision = get_object_or_404(source.revision_set, number=version)
        if variant:
            if not hasattr(revision, "review"):
                raise Http404
            original = revision.pk
        initial.update(editor.read(state, source.pk, version))
        initial.update(day=source.edition_id, alternative=bool(original),
                       sources="\n".join(initial["sources"]))
    private = variant or bool(article and article.campaign_id)
    post = request.POST if request.method == "POST" else None
    action = post.get("action") if post is not None else None
    if post is not None and action not in ("preview", "draft", "publish"):
        raise Http404
    if variant and post is not None and post.get("basis") != str(original):
        raise GovernanceConflict("Historical basis changed.")
    form = DraftForm(post if action != "publish" else None, initial=initial, state=state,
                     fixed=bool(source), variant=variant)
    publish = None
    history = []
    if article:
        history = article.revision_set.select_related("review", "author").order_by("-number")
        if article.version > article.published and "restore" not in request.GET:
            publish = PublishForm(post if action == "publish" else None,
                                  initial={"expected": article.version})
    if action == "publish":
        if not publish:
            raise Http404
        if publish.is_valid():
            editor.publish(state, article.pk, publish.cleaned_data["expected"],
                           "private" if private else "historical", publish.cleaned_data["review"])
            messages.success(request, "Versión publicada en el destino indicado.")
            return redirect("admin:annual_article_edit", article.pk)
    preview = None
    if form.is_valid():
        data = form.cleaned_data.copy()
        day = data.pop("day").isoformat()
        expected = data.pop("expected")
        campaign = data.pop("campaign", article.campaign_id if article else None)
        new_campaign = data.pop("new_campaign", "")
        try:
            preview = _preview(data, bool(original))
        except ConfigurationError:
            form.add_error(None, "Revisa las cintas del titular y del texto.")
        else:
            if action == "draft":
                if new_campaign:
                    if editor.scope(state).filter(name=new_campaign).exists():
                        raise GovernanceConflict("Campaign already exists.")
                    campaign = editor.campaign(state, new_campaign)["campaign"]
                result = editor.draft(state, article.pk if article else None, expected,
                                      day, campaign, original, data)
                messages.success(request, "Borrador guardado. La publicación no ha cambiado.")
                return redirect("admin:annual_article_edit", result["article"])
    elif source and not form.is_bound:
        preview = _preview({**initial, "sources": initial["sources"].splitlines()}, bool(original))
    context.update(
        title="Crear variante privada" if variant else "Redacción · 1967",
        form=form, preview=preview, article=article, history=history,
        private=private, variant=variant, basis=original,
        publish=publish if not form.is_bound else None, restoring="restore" in request.GET,
    )
    return render(request, "admin/annual/article.html", context)
