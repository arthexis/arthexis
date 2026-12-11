"""Use supported Django admin discovery with the Arthexis AdminSite."""

from django.contrib.admin.apps import AdminConfig


class ArthexisAdminConfig(AdminConfig):
    default_site = "arthexis.admin_site.ArthexisAdminSite"
