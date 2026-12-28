"""Manual editor inputs. No submitted publication flags or raw model writes."""
from django import forms
from django.core.validators import URLValidator

from . import editor
from .models import Category, DayReview, Edition


class DayForm(forms.Form):
    expected = forms.IntegerField(min_value=0, widget=forms.HiddenInput)
    status = forms.ChoiceField(label="Estado", choices=DayReview.STATES)
    notes = forms.CharField(label="Notas privadas", max_length=4000, required=False,
                            widget=forms.Textarea(attrs={"rows": 5}))


class DraftForm(forms.Form):
    expected = forms.IntegerField(min_value=0, widget=forms.HiddenInput)
    day = forms.DateField(label="Edición", widget=forms.DateInput(
        format="%Y-%m-%d", attrs={"type": "date", "min": "1967-01-01", "max": "1967-12-31"}))
    category = forms.ChoiceField(label="Sección")
    place = forms.CharField(label="Lugar", max_length=160)
    title = forms.CharField(label="Titular", max_length=180)
    body = forms.CharField(label="Texto", max_length=6000, widget=forms.Textarea)
    provenance = forms.CharField(label="Procedencia y firma de la fuente", max_length=400)
    sources = forms.CharField(label="Fuentes HTTPS, una por línea",
                              widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, state, fixed, variant, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["day"].disabled = fixed
        self.fields["category"].choices = [(v, v) for v in Category.objects.filter(
            revision__article__in=editor.visible(state)).distinct().order_by(
            "name").values_list("name", flat=True)]
        if variant:
            self.fields["campaign"] = forms.TypedChoiceField(
                label="Campaña privada", coerce=int, required=False, empty_value=None,
                choices=[("", "Selecciona una campaña"), *editor.scope(state).values_list("pk", "name")])
            self.fields["new_campaign"] = forms.CharField(
                label="O crear una campaña privada al guardar", max_length=100, required=False)
            self.order_fields(["campaign", "new_campaign", "day"])
        if variant or self.initial.get("alternative"):
            self.fields["body"].help_text = "Marca una sustitución con [[original|reemplazo]]."

    def clean(self):
        data = super().clean()
        if "campaign" in self.fields and bool(data.get("campaign")) == bool(data.get("new_campaign")):
            raise forms.ValidationError("Elige una campaña o escribe el nombre de una nueva.")
        return data

    def clean_day(self):
        day = self.cleaned_data["day"]
        if day.year != 1967 or not Edition.objects.filter(pk=day).exists():
            raise forms.ValidationError("Elige una edición existente de 1967.")
        return day

    def clean_sources(self):
        urls = [line.strip() for line in self.cleaned_data["sources"].splitlines() if line.strip()]
        if not 1 <= len(urls) <= 16 or len(urls) != len(set(urls)):
            raise forms.ValidationError("Indica entre una y dieciséis fuentes distintas.")
        for url in urls:
            URLValidator(schemes=["https"])(url)
            if len(url) > 1000:
                raise forms.ValidationError("El enlace supera los 1000 caracteres.")
        return urls


class PublishForm(forms.Form):
    expected = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    review = forms.CharField(label="Motivo de aprobación", max_length=400)
    confirm = forms.BooleanField(label="Confirmo la versión y el destino indicados")
