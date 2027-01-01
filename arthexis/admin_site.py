"""Editorial administration."""

from functools import wraps

from django.contrib.admin import AdminSite
from django.conf import settings
from django.shortcuts import redirect
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import path

from apps.governance.services import authorize


class ArthexisAdminSite(AdminSite):
    site_header = "Arthexis Administration"
    site_title = "Arthexis"
    index_title = "Publications"
    index_template = "admin/arthexis_index.html"
    login_template = "admin/workbench_login.html"

    def password_change(self, request, extra_context=None):
        if settings.PUBLIC_WEB:
            return redirect("password_reset")
        return super().password_change(request, extra_context)

    def has_permission(self, request):
        if not super().has_permission(request):
            return False
        try:
            authorize(actor=request.user, operation="admin.access", resource="admin")
        except PermissionDenied:
            return False
        return True

    def operational_view(self, view):
        """Redirect anonymous requests through Admin; deny unauthorized identities."""
        guarded = self.admin_view(view)

        @wraps(view)
        def wrapped(request, *args, **kwargs):
            # Admin's own guard redirects anonymous visitors to login with next.
            # Authenticated but unauthorized users must still fail closed.
            if request.user.is_authenticated and not self.has_permission(request):
                raise PermissionDenied("Owner administration required.")
            return guarded(request, *args, **kwargs)

        return wrapped

    def get_urls(self):
        from apps.annual import bitacora_views
        from arthexis.mail_views import providers
        from apps.governance.rotation_views import rotate

        operations = [
            ("governance/gway-accounts/", rotate, "gway-account-rotation"),
            ("bitacoras/", bitacora_views.index, "bitacora-index"),
            ("bitacoras/add/", bitacora_views.edit_log, "bitacora-add"),
            ("bitacoras/<slug:log_slug>/edit/", bitacora_views.edit_log, "bitacora-edit"),
            ("bitacoras/<slug:log_slug>/entries/add/", bitacora_views.edit_entry, "bitacora-entry-add"),
            ("bitacoras/<slug:log_slug>/entries/<slug:entry_slug>/edit/", bitacora_views.edit_entry, "bitacora-entry-edit"),
            ("mail/", providers, "mail-providers"),
        ]
        return [path(route, self.operational_view(view), name=name)
                for route, view, name in operations] + super().get_urls()
def render_operation(request, template, context, *, status=200):
    """Render all specialized owner views in the same Admin shell."""
    from django.contrib import admin

    request.current_app = admin.site.name
    return render(request, template, {**admin.site.each_context(request), **context}, status=status)
