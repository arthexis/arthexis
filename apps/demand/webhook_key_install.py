"""Local-only atomic key installation contract for an approved provider.

No CLI, MCP handler, network transport or automatic provider is registered here.
Only a separately authorized local provisioning component may call this API.
"""
import fcntl
import hmac
import json
import os
import secrets
import time

from django.conf import settings

from . import webhook_keys as keys
from .contracts import positive, repository_name


def install(*, repository_id, name, epoch, generation, expected_generation,
            material, overlap_seconds=0):
    """Compare-and-swap one private key record; retries never extend rotation."""
    try:
        positive(repository_id)
        positive(epoch)
        repository_name(name)
        keys._generation(generation)
        if expected_generation is not None:
            keys._generation(expected_generation)
        keys._key(material)
        if type(overlap_seconds) is not int or not 0 <= overlap_seconds <= keys.MAX_OVERLAP:
            raise keys.KeyUnavailable("Webhook key unavailable.")
        root = keys.open_store(settings.GITHUB_WEBHOOK_KEY_DIR)
        try:
            fcntl.flock(root, fcntl.LOCK_EX)
            now = int(time.time())
            try:
                previous = keys.read_record(root, repository_id, epoch)
            except FileNotFoundError:
                previous = None
            if previous is not None:
                keys._record(previous, (repository_id, name), epoch, now)
                if previous["generation"] == generation:
                    if not hmac.compare_digest(previous["active"], material):
                        raise keys.KeyUnavailable("Webhook key unavailable.")
                    return _receipt(previous)
            if expected_generation != (previous["generation"] if previous else None):
                raise keys.KeyUnavailable("Webhook key unavailable.")
            if previous and (hmac.compare_digest(previous["active"], material)
                    or (previous["previous_until"] or 0) > now):
                raise keys.KeyUnavailable("Webhook key unavailable.")
            if previous is None and overlap_seconds:
                raise keys.KeyUnavailable("Webhook key unavailable.")
            record = {"version": 1, "repository_id": repository_id, "repository": name,
                      "owner_epoch": epoch, "generation": generation, "active": material,
                      "previous": previous["active"] if previous and overlap_seconds else None,
                      "previous_until": now+overlap_seconds if previous and overlap_seconds else None}
            keys._record(record, (repository_id, name), epoch, now)
            _replace(root, f"{repository_id}-{epoch}.json", record)
            return _receipt(record)
        finally:
            os.close(root)
    except (OSError, ValueError, TypeError, UnicodeError, RecursionError):
        raise keys.KeyUnavailable("Webhook key unavailable.") from None


def _receipt(record):
    return {key: record[key] for key in ("repository_id", "owner_epoch", "generation", "previous_until")}


def _replace(root, filename, record):
    temp = ".key-" + secrets.token_hex(16)
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                 0o600, dir_fd=root)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(record, stream, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, filename, src_dir_fd=root, dst_dir_fd=root)
        os.fsync(root)
    finally:
        try:
            os.unlink(temp, dir_fd=root)
        except FileNotFoundError:
            pass


def revoke(*, repository_id, name, epoch):
    """Remove one exact key only after the trusted caller confirms revocation."""
    try:
        positive(repository_id)
        positive(epoch)
        repository_name(name)
        root = keys.open_store(settings.GITHUB_WEBHOOK_KEY_DIR)
        try:
            fcntl.flock(root, fcntl.LOCK_EX)
            try:
                record = keys.read_record(root, repository_id, epoch)
            except FileNotFoundError:
                return
            keys._record(record, (repository_id, name), epoch, int(time.time()))
            os.unlink(f"{repository_id}-{epoch}.json", dir_fd=root)
            os.fsync(root)
        finally:
            os.close(root)
    except (OSError, ValueError, TypeError, UnicodeError, RecursionError):
        raise keys.KeyUnavailable("Webhook key unavailable.") from None
