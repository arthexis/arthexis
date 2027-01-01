import hashlib
import json
from zipfile import ZipFile

from django.test import override_settings
from django.urls import reverse

from arthexis import intercal

BASE = f"/intercal/{intercal.REVISION}/"


@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_editor_without_release(client, monkeypatch, tmp_path):
    monkeypatch.delenv("ARTHEXIS_INTERCAL_ZIP", raising=False)
    assert reverse("intercal") == "/intercal"
    for path in ("/intercal", "/uranus", "/intercal/ui/runtime.js",
                 "/uranus/ui/uranus.js", BASE + "site/engine.mjs"):
        assert client.get(path).status_code == client.head(path).status_code == 404
    assert client.post("/intercal").status_code == 405
    with override_settings(PUBLIC_WEB=False):
        page = client.get("/intercal")
        assert client.get("/intercal-67").content == page.content
        assert client.get("/intercal/ui/runtime.js").status_code == 200
        assert client.head(BASE + "site/engine.mjs").status_code == 503
    assert b"<title>INTERCAL</title>" in page.content
    assert b"<h1>INTERCAL<span>.</span></h1>" in page.content
    assert page.status_code == 200
    assert (BASE + intercal.SOURCE).encode() in page.content
    assert b"__REVISION__" not in page.content
    assert "worker-src 'self'" in page["Content-Security-Policy"]
    assert "'unsafe-eval'" not in page["Content-Security-Policy"]
    assert client.get("/intercal/ui/secrets").status_code == 404
    fake = tmp_path / "wrong.zip"
    fake.write_bytes(b"not the release")
    monkeypatch.setenv("ARTHEXIS_INTERCAL_ZIP", str(fake))
    assert client.get(BASE + "site/ick.wasm").status_code == 404
    assert client.get("/uranus").status_code == client.get("/intercal").status_code == 404


@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_pinned_members(client, monkeypatch, tmp_path):
    path = tmp_path / "pair.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "site/worker.mjs", b'"-DICK_HAVE_STDINT_H=1" ["program","+wimpmode"]'
        )
        archive.writestr(
            "site/vendor/browsercc/index.js",
            b'import Clang from "./clang.js";\nimport LLD from "./lld.js";\n'
            b'const sysroot = await (await fetch(new URL("sysroot.tar", import.meta.url).href)).arrayBuffer();\n'
            b'const invocation = await getCompilerInvocation(fileName, source, flags);',
        )
        archive.writestr("site/sbom.cdx.json", json.dumps({
            "metadata": {"component": {"version": intercal.REVISION}},
            "components": [{"name": name, "version": "abcde123" * 5, "description": "Arthexis fork of 1.23."} for name in (
                "C-INTERCAL emitter", "C-INTERCAL libick and headers")],
        }))
        archive.writestr("site/ick.wasm", b"wasm")
        archive.writestr(intercal.SOURCE, b"source")
        archive.writestr("other", b"private")
    monkeypatch.setenv("ARTHEXIS_INTERCAL_ZIP", str(path))
    monkeypatch.setattr(
        intercal, "DIGEST", hashlib.sha256(path.read_bytes()).hexdigest()
    )
    try:
        for url in ("/intercal", "/uranus", "/intercal/ui/runtime.js", "/uranus/ui/uranus.js"):
            assert client.get(url).status_code == 200
        selector = client.get("/intercal/ui/edition.js").content
        assert b'const version = "1.23"' in selector and b"abcde123" not in selector
        assert client.get("/intercal/ui/programs.js").status_code == 200
        worker = client.get(BASE + "site/engine.mjs")
        assert b"-DHAVE_STDARG_H=1" in worker.content
        assert b"+wimpmode" not in worker.content
        assert b"toolchain.mjs" not in worker.content
        assert client.get(BASE + "site/session.mjs").status_code == 503
        session = client.get("/intercal/ui/session.js")
        assert BASE.encode() in session.content
        assert session["Cache-Control"] == "no-cache"
        assert client.get("/intercal/ui/toolchain.js").status_code == 404
        adapter = client.get(BASE + "site/vendor/browsercc/toolchain.mjs")
        assert adapter["Cache-Control"] == "no-cache"
        assert b"const sysroot = assets.sysroot" in adapter.content
        assert adapter.content.count(b"await getCompilerInvocation(") == 1
        assert adapter.content.count(b"await invocationFor(") == 1
        assert client.head(BASE + "site/ick.wasm")["Content-Type"] == "application/wasm"
        for name, data in [("site/ick.wasm", b"wasm"), (intercal.SOURCE, b"source")]:
            response = client.get(BASE + name)
            assert b"".join(response.streaming_content) == data
        for name in ["other", "site/../other", "site/missing"]:
            assert client.get(BASE + name).status_code == 404
        assert client.post(BASE + "site/worker.mjs").status_code == 405
    finally:
        intercal._archive.cache_clear()

def test_compiler_version_requires_an_attested_pair(monkeypatch):
    emitter = {"name": "C-INTERCAL emitter", "version": "a"*40}
    runtime = {"name": "C-INTERCAL libick and headers", "version": "a"*40}
    pair = {"metadata": {"component": {"version": intercal.REVISION}}, "components": [emitter, runtime]}

    class Release:
        def read(self, path):
            assert path == "site/sbom.cdx.json"
            return json.dumps(pair)

    monkeypatch.setattr(intercal, "_release", Release)
    assert intercal._compiler_version() == b""
    emitter["description"] = "Version 3.1 of another tool. Arthexis fork of 2.01.3. Wasm."
    assert intercal._compiler_version() == b"2.01.3"
    runtime["version"] = "b"*40
    assert intercal._compiler_version() == b""
    emitter["version"] = runtime["version"]
    emitter["description"] = "Arthexis fork of 4.05."
    assert intercal._compiler_version() == b"4.05"
    pair["metadata"]["component"]["version"] = "c"*40
    assert intercal._compiler_version() == b""
