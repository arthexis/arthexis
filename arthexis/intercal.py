"""Anonymous INTERCAL editor. Only the browser handles user programs."""

import hashlib
import os
from functools import lru_cache
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from asgiref.sync import sync_to_async
from django.core.handlers.asgi import ASGIRequest
from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from django.views.decorators.http import require_safe

from arthexis.public_web import public_view

REVISION = "c68889f4d4f508620cafb597a6993f586877e202"
DIGEST = "f4d446ff88c3ebffcd30a072f71109d1bb71b8db87b54b3f0987b8f551422d74"
SOURCE = "intercaller-wasm-source.tar.gz"
UI = Path(__file__).with_name("intercal_ui")
CSP = (
    "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; "
    "worker-src 'self'; connect-src 'self'; style-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
TYPES = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".wasm": "application/wasm",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
    ".css": "text/css",
    ".gz": "application/gzip",
}


@lru_cache(maxsize=1)
def _archive(path):
    # Keep the verified descriptor. Never extract or resolve request paths on disk.
    handle = Path(path).open("rb")  # noqa: SIM115 - retained by the cached ZIP
    try:
        if hashlib.file_digest(handle, "sha256").hexdigest() != DIGEST:
            raise BadZipFile("Unexpected Intercaller revision")
        handle.seek(0)
        return ZipFile(handle)
    except Exception:
        handle.close()
        raise


def _headers(response):
    response["Content-Security-Policy"] = CSP
    response["X-Content-Type-Options"] = "nosniff"
    response["Cross-Origin-Resource-Policy"] = "same-origin"
    return response


@public_view
@require_safe
def editor(request, filename="index.html"):
    """Serve the editor only with a verified release on public hosts."""
    if filename not in {"index.html", "editor.js", "runtime.js", "editor.css"}:
        raise Http404
    return _ui(filename)


@public_view
@require_safe
def uranus(request, filename="uranus.html"):
    """Public local-first notebook with the same isolated INTERCAL engine."""
    if filename not in {"uranus.html", "uranus.js", "uranus.css"}:
        raise Http404
    return _ui(filename)


def _release():
    try:
        return _archive(os.environ.get("ARTHEXIS_INTERCAL_ZIP", ""))
    except (OSError, BadZipFile, ValueError) as error:
        if settings.PUBLIC_WEB:
            raise Http404 from error
        raise


def _ui(filename):
    if settings.PUBLIC_WEB:
        _release()
    data = (UI / filename).read_bytes().replace(b"__REVISION__", REVISION.encode())
    response = HttpResponse(data, content_type=TYPES[Path(filename).suffix])
    response["Cache-Control"] = "no-cache"
    return _headers(response)


async def _async_chunks(stream):
    try:
        read = sync_to_async(stream.read)
        while chunk := await read(131072):
            yield chunk
    finally:
        stream.close()


def _worker(archive):
    # Keep relative module and runtime imports beside the audited worker.
    source = archive.read("site/worker.mjs")
    old = b'"-DICK_HAVE_STDINT_H=1"'
    mode = b'["program","+wimpmode"]'
    if source.count(old) != 1 or source.count(mode) != 1:
        raise BadZipFile("Worker contract changed")
    body = source.replace(old, b'"-DHAVE_STDARG_H=1",' + old).replace(
        mode, b'["program"]'
    )
    notice = (
        b"// SPDX-License-Identifier: GPL-2.0-or-later\n"
        b"// Intercaller c68889f4, modified by Arthexis 2026-12-27.\n"
        b"// Use variadic array prototypes and traditional Roman I/O.\n"
    )
    response = HttpResponse(notice + body, content_type="text/javascript")
    response["Cache-Control"] = "no-cache"
    return _headers(response)


@public_view
@require_safe
def asset(request, member):
    """Serve pinned members and the source-visible worker adapter."""
    if member != SOURCE and not member.startswith("site/"):
        raise Http404
    try:
        archive = _release()
        if member == "site/engine.mjs":
            return _worker(archive)
        entry = archive.getinfo(member)
    except KeyError as error:
        raise Http404 from error
    except (OSError, BadZipFile, ValueError):
        return HttpResponse(status=503, headers={"Cache-Control": "no-store"})
    if request.method == "HEAD":
        response = HttpResponse()
    else:
        stream = archive.open(entry)
        if isinstance(request, ASGIRequest):
            response = StreamingHttpResponse(_async_chunks(stream))
        else:
            response = FileResponse(stream)
            response.block_size = 131072
    response["Content-Type"] = TYPES.get(
        Path(member).suffix, "application/octet-stream"
    )
    response["Content-Length"] = entry.file_size
    response["Cache-Control"] = "public, max-age=31536000, immutable"
    return _headers(response)
