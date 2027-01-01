"""Single-purpose pairing for the trusted local relay, independent of MCP."""
import os
import re

from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError

from apps.governance.models import ExternalAccount
from apps.governance.operator_sessions import approve
from apps.governance.services import _atomic, _lock_owner, GovernanceConflict


def approve_browser(principal, scope, challenge_id):
    """Accept identity only from an authenticated execute context."""
    if scope != "execute" or not isinstance(principal, str) or not re.fullmatch("[0-9a-f]{24}", principal):
        raise PermissionDenied
    with _atomic():
        state = _lock_owner()
        if not state:
            raise PermissionDenied
        account = ExternalAccount.objects.filter(
            owner_epoch=state.epoch, provider="gway-remote", subject=principal,
            revoked_at__isnull=True).first()
        if not account:
            raise PermissionDenied
        return approve(account=account, challenge_id=challenge_id)


class Command(BaseCommand):
    help = "Approve one browser challenge from the trusted execute relay."

    def add_arguments(self, parser):
        parser.add_argument("challenge")

    def handle(self, **options):
        try:
            approve_browser(os.getenv("GWAY_PROVIDER_PRINCIPAL"), os.getenv("GWAY_PROVIDER_SCOPE"),
                            options["challenge"])
        except (PermissionDenied, GovernanceConflict):
            raise CommandError("Pairing unavailable.") from None
