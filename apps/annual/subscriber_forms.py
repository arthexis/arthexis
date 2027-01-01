"""Explicit forms for the owner's subscriber timeline; no editorial privileges."""
from django import forms

from .feed import public_revisions
from .models import SubscriberBitacora, SubscriberEntry


class SubscriberBitacoraForm(forms.ModelForm):
    class Meta:
        model = SubscriberBitacora
        fields = ["name", "summary"]
        labels = {"name": "Personaje", "summary": "Resumen"}
        widgets = {"summary": forms.Textarea(attrs={"rows": 4})}


class SubscriberEntryForm(forms.ModelForm):
    revisions = forms.CharField(label="Revisiones de noticias de 1967 (IDs separados por comas)",
                                max_length=300, required=False)

    class Meta:
        model = SubscriberEntry
        fields = ["title", "start", "end", "precision", "summary", "place", "source_url", "evidence", "context", "revisions"]
        labels = {"title": "Título del evento", "start": "Fecha inicial", "end": "Fecha final",
                  "precision": "Precisión", "summary": "Resumen", "place": "Lugar",
                  "source_url": "Fuente HTTPS (opcional)", "evidence": "Evidencia documental",
                  "context": "Hecho contextual"}
        widgets = {k: forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}) for k in ("start", "end")}
        widgets["summary"] = forms.Textarea(attrs={"rows": 4})

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["revisions"] = ", ".join(str(pk) for pk in self.instance.revisions.filter(
                pk__in=public_revisions().values("pk")).values_list("pk", flat=True))

    def clean_revisions(self):
        try:
            ids = {int(v.strip()) for v in self.cleaned_data["revisions"].split(",") if v.strip()}
        except ValueError as exc:
            raise forms.ValidationError("Indica identificadores numéricos.") from exc
        if len(ids) > 16:
            raise forms.ValidationError("Máximo 16 noticias.")
        revisions = public_revisions().filter(pk__in=ids)
        if revisions.count() != len(ids):
            raise forms.ValidationError("Incluye únicamente revisiones históricas publicadas y revisadas.")
        return revisions
