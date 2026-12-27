import hashlib
from zipfile import ZipFile

from django.test import override_settings
from django.urls import reverse

from arthexis import intercal

BASE = f"/intercal/{intercal.REVISION}/"


@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_editor_without_release(client, monkeypatch, tmp_path):
    monkeypatch.delenv("ARTHEXIS_INTERCAL_ZIP", raising=False)
    assert reverse("intercal") == "/intercal"
    page = client.get("/intercal")
    assert page.status_code == 200
    assert (BASE + intercal.SOURCE).encode() in page.content
    assert b"__REVISION__" not in page.content
    assert "worker-src 'self'" in page["Content-Security-Policy"]
    assert "'unsafe-eval'" not in page["Content-Security-Policy"]
    assert client.get("/intercal/ui/runtime.js").status_code == 200
    assert client.get("/intercal/ui/secrets").status_code == 404
    assert client.post("/intercal").status_code == 405
    assert client.head(BASE + "site/engine.mjs").status_code == 503
    fake = tmp_path / "wrong.zip"
    fake.write_bytes(b"not the release")
    monkeypatch.setenv("ARTHEXIS_INTERCAL_ZIP", str(fake))
    assert client.get(BASE + "site/ick.wasm").status_code == 503


@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_pinned_members(client, monkeypatch, tmp_path):
    path = tmp_path / "pair.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "site/worker.mjs", b'"-DICK_HAVE_STDINT_H=1" ["program","+wimpmode"]'
        )
        archive.writestr("site/ick.wasm", b"wasm")
        archive.writestr(intercal.SOURCE, b"source")
        archive.writestr("other", b"private")
    monkeypatch.setenv("ARTHEXIS_INTERCAL_ZIP", str(path))
    monkeypatch.setattr(
        intercal, "DIGEST", hashlib.sha256(path.read_bytes()).hexdigest()
    )
    try:
        worker = client.get(BASE + "site/engine.mjs")
        assert b"-DHAVE_STDARG_H=1" in worker.content
        assert b"+wimpmode" not in worker.content
        assert client.head(BASE + "site/ick.wasm")["Content-Type"] == "application/wasm"
        for name, data in [("site/ick.wasm", b"wasm"), (intercal.SOURCE, b"source")]:
            response = client.get(BASE + name)
            assert b"".join(response.streaming_content) == data
        for name in ["other", "site/../other", "site/missing"]:
            assert client.get(BASE + name).status_code == 404
        assert client.post(BASE + "site/worker.mjs").status_code == 405
    finally:
        intercal._archive.cache_clear()
