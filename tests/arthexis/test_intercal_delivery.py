import asyncio
import gzip
import hashlib
import os
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pytest
from django.test import AsyncRequestFactory, override_settings

from arthexis import intercal
from arthexis.intercal_delivery import MEMBERS, select_encoding

BASE = f"/intercal/{intercal.REVISION}/"


@pytest.mark.parametrize("header, expected", [
    ("", False), ("br", False), ("br, GZip", True), ("gzip; q=0, *", False),
    ("gzip;q=0.3, identity;q=0.8", False), ("gzip;q=0.2", True),
    ("gzip;q=bogus", False), ("gzip2", False), ("*;q=1", True),
])
def test_negotiation(header, expected):
    assert select_encoding(header, gzip_available=True) == ("gzip" if expected else "identity")


@pytest.fixture
def release(monkeypatch, tmp_path):
    path = tmp_path / "fixture.zip"
    data = {name: os.urandom(280000) for name in MEMBERS}
    with ZipFile(path, "w") as archive:
        for name, raw in data.items():
            entry = ZipInfo(name)
            entry.compress_type = ZIP_DEFLATED
            # Local ZIP64 extra bytes differ from the central directory.
            with archive.open(entry, "w", force_zip64=True) as stream:
                stream.write(raw)
        archive.writestr("site/other.wasm", b"other", ZIP_DEFLATED)
    monkeypatch.setenv("ARTHEXIS_INTERCAL_ZIP", str(path))
    monkeypatch.setattr(intercal, "DIGEST", hashlib.sha256(path.read_bytes()).hexdigest())
    try:
        yield data
    finally:
        intercal._archive.cache_clear()


@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
@pytest.mark.skipif(not hasattr(os, "pread"), reason="Requires positional reads")
def test_interleaved_members(client, release):
    streams = {}
    for name in release:
        url = BASE + name
        headers = {"HTTP_ACCEPT_ENCODING": "br, gzip"}
        head = client.head(url, **headers)
        get = client.get(url, **headers)
        assert get.status_code == head.status_code == 200
        assert head.content == b""
        assert head["Content-Encoding"] == get["Content-Encoding"] == "gzip"
        assert "Accept-Encoding" in get["Vary"]
        assert "immutable" in get["Cache-Control"]
        assert get["Content-Length"] == head["Content-Length"]
        assert get["Content-Type"] == head["Content-Type"]
        streams[name] = iter(get.streaming_content), int(get["Content-Length"])
    chunks = {name: [next(stream), next(stream)] for name, (stream, _) in streams.items()}
    for name, (stream, size) in streams.items():
        identity = client.get(BASE + name, HTTP_ACCEPT_ENCODING="gzip;q=0")
        assert "Content-Encoding" not in identity and "Accept-Encoding" in identity["Vary"]
        assert b"".join(identity.streaming_content) == release[name]
        encoded = b"".join(chunks[name]) + b"".join(stream)
        assert len(encoded) == size
        assert gzip.decompress(encoded) == release[name]
    other = client.get(BASE + "site/other.wasm", HTTP_ACCEPT_ENCODING="gzip")
    assert "Content-Encoding" not in other
    assert b"".join(other.streaming_content) == b"other"


@pytest.mark.skipif(not hasattr(os, "pread"), reason="Requires positional reads")
def test_asgi_delivery(release):
    name = "site/ick.wasm"
    request = AsyncRequestFactory().get(BASE + name, headers={"Accept-Encoding": "gzip"})
    response = intercal.asset(request, name)
    assert response.is_async

    async def collect():
        return b"".join([chunk async for chunk in response])

    assert gzip.decompress(asyncio.run(collect())) == release[name]


def test_fallback_without_position_reads(client, release, monkeypatch):
    monkeypatch.delattr(os, "pread", raising=False)
    name = "site/ick.wasm"
    response = client.get(BASE + name, HTTP_ACCEPT_ENCODING="gzip")
    assert "Content-Encoding" not in response
    assert b"".join(response.streaming_content) == release[name]


@pytest.mark.parametrize("header", [
    "gzip;q=0, identity;q=0", "*;q=0", "br, identity;q=0", "gzip;q=0, *;q=0",
])
def test_no_acceptable_representation(client, release, header):
    for method in (client.get, client.head):
        response = method(BASE + "site/ick.wasm", HTTP_ACCEPT_ENCODING=header)
        assert response.status_code == 406 and response.content == b""
        assert "Accept-Encoding" in response["Vary"]
        assert response["Cache-Control"] == "no-store"
        assert "Content-Encoding" not in response


def test_no_position_reads_cannot_override_identity_refusal(client, release, monkeypatch):
    monkeypatch.delattr(os, "pread", raising=False)
    for method in (client.get, client.head):
        for header in ("gzip, identity;q=0", "*;q=0, gzip"):
            response = method(BASE + "site/ick.wasm", HTTP_ACCEPT_ENCODING=header)
            assert response.status_code == 406 and response.content == b""
            assert "Accept-Encoding" in response["Vary"]
            assert response["Cache-Control"] == "no-store"


@pytest.mark.skipif(not hasattr(os, "pread"), reason="Requires positional reads")
@pytest.mark.parametrize("coding", ["gzip", "identity"])
def test_explicit_override_of_wildcard(client, release, coding):
    name = "site/ick.wasm"
    headers = {"HTTP_ACCEPT_ENCODING": f"*;q=0, {coding};q=0.5"}
    get = client.get(BASE + name, **headers)
    head = client.head(BASE + name, **headers)
    assert get.status_code == head.status_code == 200
    assert head.get("Content-Encoding", "identity") == get.get("Content-Encoding", "identity") == coding
    body = b"".join(get.streaming_content)
    assert int(head["Content-Length"]) == len(body)
    assert (gzip.decompress(body) if coding == "gzip" else body) == release[name]
