"""Owner-governed Workbench provider configuration."""
from django import forms
from django.core.exceptions import ValidationError
from django.views.decorators.http import require_http_methods
from apps.base.models import MailProvider, MailDelivery
from arthexis.admin_site import render_operation
from arthexis.mail_provider import configure
from arthexis.gway_mail import configured


class ProviderForm(forms.Form):
    name = forms.SlugField(max_length=50, initial="bastion")
    sender = forms.EmailField()
    enabled = forms.BooleanField(required=False)
    priority = forms.IntegerField(min_value=0, max_value=10000, initial=100)


@require_http_methods(["GET", "POST"])
def providers(request):
    form = ProviderForm(request.POST if request.method == "POST" else None)
    status = 200
    if request.method == "POST":
        if form.is_valid():
            try:
                configure(actor=request.user, **form.cleaned_data)
            except ValidationError:
                form.add_error(None, "Invalid provider configuration.")
                status = 400
        else:
            status = 400
    return render_operation(request, "admin/mail_providers.html", {
        "title": "Mail providers", "form": form,
        "configured": configured(),
        "providers": MailProvider.objects.order_by("priority", "pk"),
        "deliveries": MailDelivery.objects.order_by("-pk")[:20],
    }, status=status)
