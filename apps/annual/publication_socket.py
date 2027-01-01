"""Private Unix socket ingress. The existing node relay is the attester."""
import os
from pathlib import Path
import pwd
import re
import socket
import struct

from django.conf import settings
from django.core.exceptions import PermissionDenied
from apps.configuration.codec import loads

from .publications import PublicationProvider


def accept_provider(connection, source, *, relay_uid, revision):
    """Identity is a fixed first frame from the authenticated local peer."""
    _, uid, _ = struct.unpack("3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if uid != relay_uid:
        raise PermissionDenied("Publication relay peer denied.")
    line = source.readline(513)
    if not line or len(line) > 512 or not line.endswith(b"\n"):
        raise PermissionDenied("Invalid Publication relay frame.")
    try:
        hello = loads(line.decode("utf-8"))
        if (type(hello) is not dict or set(hello) != {"revision", "principal", "scope"}
                or hello["revision"] != revision):
            raise ValueError
        principal, scope = hello["principal"], hello["scope"]
        if (principal, scope) != (None, None) and (
                type(principal) is not str or not re.fullmatch(r"[0-9a-f]{24}", principal)
                or scope not in ("read", "execute")):
            raise ValueError
    except (ValueError, UnicodeError, TypeError):
        raise PermissionDenied("Invalid Publication relay frame.") from None
    return PublicationProvider(principal, scope)


def production_provider(source):
    """Fail closed rather than opening a clone-local or uninitialized database."""
    root = Path("/opt/arthexis")
    release = settings.BASE_DIR.resolve()
    db = Path("/var/lib/arthexis/db.sqlite3")
    if (os.geteuid() != pwd.getpwnam("arthexis").pw_uid
            or release != (root / "current").resolve(strict=True)
            or release.parent.parent != root / "releases"
            or not re.fullmatch(r"[0-9a-f]{40}", release.parent.name)
            or (root / ".activation-pending").exists()
            or settings.DATABASE_PATH != db or db.is_symlink() or not db.is_file()):
        raise PermissionDenied("Publication production context unavailable.")
    with socket.fromfd(0, socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        return accept_provider(connection, source, relay_uid=pwd.getpwnam("ubuntu").pw_uid,
                               revision=release.parent.name)
