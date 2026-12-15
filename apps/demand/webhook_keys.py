"""Receiver-side keyring contract; no network or public provisioning operation."""
import json
import os
import re
import secrets
import stat
import time
from uuid import UUID

from django.conf import settings

MAX_FILE = 2048
MAX_OVERLAP = 86400
HEX_KEY = re.compile(r"[a-f0-9]{64}")


class KeyUnavailable(ValueError):
    """Sanitized: no key material, filesystem paths or raw exceptions."""


def generate():
    """256-bit key for an independently approved provisioning provider."""
    return secrets.token_hex(32)


def _key(value):
    if type(value) is not str or not HEX_KEY.fullmatch(value):
        raise KeyUnavailable("Webhook key unavailable.")
    return value.encode("ascii")


def _generation(value):
    if type(value) is not str or str(UUID(value)) != value:
        raise KeyUnavailable("Webhook key unavailable.")
    return value


def _record(raw, repository, epoch, now):
    if (type(raw) is not dict or set(raw) != {
            "version", "repository_id", "repository", "owner_epoch",
            "generation", "active", "previous", "previous_until"}
            or type(raw["version"]) is not int or raw["version"] != 1
            or type(raw["repository_id"]) is not int or raw["repository_id"] != repository[0]
            or raw["repository"] != repository[1]
            or type(raw["owner_epoch"]) is not int or raw["owner_epoch"] != epoch):
        raise KeyUnavailable("Webhook key unavailable.")
    _generation(raw["generation"])
    active = _key(raw["active"])
    old, expires = raw["previous"], raw["previous_until"]
    if old is None and expires is None:
        return (active,)
    previous = _key(old)
    if (previous == active or type(expires) is not int or expires <= 0
            or expires > now + MAX_OVERLAP):
        raise KeyUnavailable("Webhook key unavailable.")
    return (active, previous) if expires > now else (active,)


def _private(fd, *, directory=False):
    info = os.fstat(fd)
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (not kind(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077
            or (not directory and (info.st_nlink != 1 or info.st_size > MAX_FILE))):
        raise KeyUnavailable("Webhook key unavailable.")


def candidates(repository_id, name, epoch, *, now=None):
    """Return at most two keys; no fallback if a scoped store is configured."""
    if (type(repository_id) is not int or not 0 < repository_id < 2**53
            or type(epoch) is not int or not 0 < epoch < 2**53):
        raise KeyUnavailable("Webhook key unavailable.")
    directory = settings.GITHUB_WEBHOOK_KEY_DIR
    if not directory:
        scope = f"{repository_id}:{epoch}:{name}"
        secret = settings.GITHUB_WEBHOOK_SECRET
        if settings.GITHUB_WEBHOOK_LEGACY_SCOPE == scope and len(secret.encode("utf-8")) >= 32:
            return (secret.encode("utf-8"),)
        raise KeyUnavailable("Webhook key unavailable.")
    try:
        root = open_store(directory)
        try:
            raw = read_record(root, repository_id, epoch)
        finally:
            os.close(root)
        return _record(raw, (repository_id, name), epoch,
                       int(time.time()) if now is None else now)
    except (OSError, ValueError, TypeError, UnicodeError, RecursionError):
        raise KeyUnavailable("Webhook key unavailable.") from None


def open_store(directory):
    if not directory or not os.path.isabs(directory):
        raise KeyUnavailable("Webhook key unavailable.")
    root = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        _private(root, directory=True)
    except BaseException:
        os.close(root)
        raise
    return root


def read_record(root, repository_id, epoch):
    fd = os.open(f"{repository_id}-{epoch}.json",
                 os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root)
    try:
        _private(fd)
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(MAX_FILE + 1)
    finally:
        os.close(fd)
    if len(data) > MAX_FILE:
        raise KeyUnavailable("Webhook key unavailable.")
    def unique_pairs(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise KeyUnavailable("Webhook key unavailable.")
        return result
    return json.loads(data, object_pairs_hook=unique_pairs)
