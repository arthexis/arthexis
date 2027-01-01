"""Anonymous INTERCAL editor. Only the browser handles user programs."""

import hashlib
import json
import re
import os
from functools import lru_cache
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from asgiref.sync import sync_to_async
from django.core.handlers.asgi import ASGIRequest
from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from django.utils.cache import patch_vary_headers
from django.views.decorators.http import require_safe

from arthexis.intercal_delivery import NotAcceptable, representation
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
    if filename not in {"index.html", "editor.js", "runtime.js", "editor.css", "session.js", "cards.js", "programs.js", "deck.js", "edition.js", "edition.css"}:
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


def _compiler_version():
    """Read the upstream version attested by the verified compiler pair."""
    try:
        manifest = json.loads(_release().read("site/sbom.cdx.json"))
        emitter, = (item for item in manifest["components"] if item["name"] == "C-INTERCAL emitter")
        runtime, = (item for item in manifest["components"] if item["name"] == "C-INTERCAL libick and headers")
        revision = emitter["version"]
        if (manifest["metadata"]["component"]["version"] == REVISION
                and revision == runtime["version"] and re.fullmatch(r"[a-f0-9]{40}", revision)):
            # This SBOM uses git IDs in version. Only the explicit upstream
            # declaration identifies the compiler release (also AC_INIT in SOURCE).
            versions = re.findall(r"\bArthexis fork of ([0-9]+(?:\.[0-9]+){1,2})\.(?=\s|$)",
                                  emitter["description"])
            if len(versions) == 1:
                return versions[0].encode("ascii")
    except (OSError, BadZipFile, ValueError, KeyError, TypeError):
        pass
    return b""


def _ui(filename):
    if settings.PUBLIC_WEB:
        _release()
    data = (UI / filename).read_bytes().replace(b"__REVISION__", REVISION.encode())
    if filename == "edition.js":
        data = data.replace(b"__COMPILER__", _compiler_version())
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


def _toolchain(archive):
    source = archive.read("site/vendor/browsercc/index.js")
    imports = b'import Clang from "./clang.js";\nimport LLD from "./lld.js";'
    fetch = b'await (await fetch(new URL("sysroot.tar", import.meta.url).href)).arrayBuffer()'
    driver = b"await getCompilerInvocation(fileName, source, flags)"
    if any(source.count(token) != 1 for token in (imports, fetch, driver)):
        raise BadZipFile("BrowserCC contract changed")
    body = source.replace(fetch, b"assets.sysroot").replace(
        driver, b"await invocationFor(fileName, source, flags)"
    )
    return _adapter(body.replace(imports, (UI / "toolchain.js").read_bytes()))


def _adapter(body):
    response = HttpResponse(body, content_type="text/javascript")
    response["Cache-Control"] = "no-cache"
    return _headers(response)


def _worker(archive, *, session=False):
    # Keep relative module and runtime imports beside the audited worker.
    source = archive.read("site/worker.mjs")
    old = b'"-DICK_HAVE_STDINT_H=1"'
    mode = b'["program","+wimpmode"]'
    if source.count(old) != 1 or source.count(mode) != 1:
        raise BadZipFile("Worker contract changed")
    body = source.replace(old, b'"-DHAVE_STDARG_H=1",' + old).replace(
        mode, b'["program"]'
    )
    if not session:
        return _adapter(
            b"// SPDX-License-Identifier: GPL-2.0-or-later\n"
            b"// Intercaller c68889f4, modified by Arthexis 2026-12-27.\n"
            b"// Use variadic array prototypes and traditional Roman I/O.\n" + body
        )
    # Keep the original wrapper and all immutable ZIP URLs byte-exact.
    changes = (
        (b'import {compile} from "./vendor/browsercc/index.js";',
         b'import {compile, prepare} from "./vendor/browsercc/toolchain.mjs";'),
        (b"for(const file of [", b"await Promise.all(["),
        (b'"libick.a"]){', b'"libick.a"].map(async file => {'),
        (b"}\n    return files;", b"}));\n    return files;"),
        (b"let module,hit=false", b"let load_ms=0,module,hit=false"),
        (b"let runtime, cached;", b"let runtime, cached;\n" + (UI / "preload.js").read_bytes()),
        (b"self.onmessage=async ({data})=>{",
         b'self.onmessage=async ({data})=>{ if(data?.mode==="prepare")return warm();'),
        (b"const m=await createIck({",
         b"const startLoad=performance.now(),emitter=await prepareCompiler();"
         b"load_ms=performance.now()-startLoad;"
         b"const m=await createIck({instantiateWasm(imports,ready){"
         b"const instance=new WebAssembly.Instance(emitter,imports);"
         b"ready(instance,emitter);return instance.exports;},"),
        (b"runtime??=loadRuntime().catch(error=>{runtime=null;throw error;});", b""),
        (b"compile:compilation,\n        run:", b"compile:compilation,load_ms,\n        run:"),
    )
    for token, replacement in changes:
        if body.count(token) != 1:
            raise BadZipFile("Worker adapter contract changed")
        body = body.replace(token, replacement)
    notice = (
        b"// SPDX-License-Identifier: GPL-2.0-or-later\n"
        b"// Intercaller c68889f4, Arthexis adapter for traditional I/O,\n"
        b"// variadic prototypes and parallel toolchain loading.\n"
    )
    return _adapter(notice + body)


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
        if member == "site/session.mjs":
            return _worker(archive, session=True)
        if member == "site/vendor/browsercc/toolchain.mjs":
            return _toolchain(archive)
        entry = archive.getinfo(member)
        encoded, varies = representation(request, archive, entry)
    except NotAcceptable:
        return _headers(HttpResponse(status=406, headers={
            "Cache-Control": "no-store", "Vary": "Accept-Encoding",
        }))
    except KeyError as error:
        raise Http404 from error
    except (OSError, BadZipFile, ValueError):
        return HttpResponse(status=503, headers={"Cache-Control": "no-store"})
    if request.method == "HEAD":
        response = HttpResponse()
    else:
        stream = encoded or archive.open(entry)
        if isinstance(request, ASGIRequest):
            response = StreamingHttpResponse(_async_chunks(stream))
        else:
            response = FileResponse(stream)
            response.block_size = 131072
    response["Content-Type"] = TYPES.get(
        Path(member).suffix, "application/octet-stream"
    )
    if varies:
        patch_vary_headers(response, ["Accept-Encoding"])
    if encoded:
        response["Content-Encoding"] = "gzip"
    response["Content-Length"] = encoded.length if encoded else entry.file_size
    response["Cache-Control"] = "public, max-age=31536000, immutable"
    return _headers(response)
