"""Offer the pinned ZIP's existing raw DEFLATE streams as RFC 1952 gzip."""

import os
import re
import struct
from zipfile import ZIP_DEFLATED, BadZipFile

MEMBERS = frozenset({
    "site/ick.wasm",
    "site/vendor/browsercc/clang.wasm",
    "site/vendor/browsercc/lld.wasm",
    "site/vendor/browsercc/sysroot.tar",
})
_HEADER = bytes.fromhex("1f 8b 08 00 00 00 00 00 00 ff")
_LOCAL = struct.Struct("<4s4xH16xHH")


class NotAcceptable(Exception):
    """Neither available representation is permitted by the client."""


def select_encoding(header, *, gzip_available):
    """Prefer gzip on a tie. An explicit coding overrides the wildcard."""
    weights = {}
    for value in header.lower().split(","):
        coding, sep, params = value.strip().partition(";")
        if not sep:
            weight = 1
        elif match := re.fullmatch(r"\s*q=(0(?:\.\d{0,3})?|1(?:\.0{0,3})?)", params):
            weight = float(match[1])
        else:
            weight = 0
        weights[coding.strip()] = weight
    gzip = weights.get("gzip", weights.get("x-gzip", weights.get("*", 0)))
    if gzip_available and gzip > 0 and gzip >= weights.get("identity", 0):
        return "gzip"
    # RFC 9110 §12.5.3: identity is acceptable by default, unless
    # explicitly refused or excluded by *;q=0 without an override.
    if weights.get("identity", weights.get("*", 1)) > 0:
        return "identity"
    raise NotAcceptable


class GzipMember:
    """Read a bounded slice of the verified descriptor without moving its cursor."""

    def __init__(self, archive, entry):
        # PKWARE APPNOTE 4.3.7. The local extra field can differ from the
        # central directory. Use the latter for size/CRC even with a descriptor.
        self._file = archive.fp
        header = os.pread(self._file.fileno(), _LOCAL.size, entry.header_offset)
        if len(header) != _LOCAL.size:
            raise BadZipFile("Incomplete local header")
        magic, method, name, extra = _LOCAL.unpack(header)
        if magic != b"PK\x03\x04" or method != ZIP_DEFLATED or entry.flag_bits & 1:
            raise BadZipFile("Expected plain DEFLATE member")
        self._offset = entry.header_offset + _LOCAL.size + name + extra
        self._remaining = entry.compress_size
        self._prefix = _HEADER
        self._suffix = struct.pack("<II", entry.CRC, entry.file_size % (1 << 32))
        self.length = len(_HEADER) + entry.compress_size + len(self._suffix)

    def read(self, size):
        """Return at most size bytes for Django's synchronous and async streams."""
        if self._prefix:
            chunk, self._prefix = self._prefix[:size], self._prefix[size:]
            return chunk
        if self._remaining:
            chunk = os.pread(self._file.fileno(), min(size, self._remaining), self._offset)
            if not chunk:
                raise BadZipFile("Incomplete DEFLATE member")
            self._remaining -= len(chunk)
            self._offset += len(chunk)
            return chunk
        chunk, self._suffix = self._suffix[:size], self._suffix[size:]
        return chunk

    def close(self):
        """The cached archive owns the descriptor."""
        self._file = None


def representation(request, archive, entry):
    """Return an optional gzip stream and whether to vary the cache key."""
    if entry.filename not in MEMBERS:
        return None, False
    encoding = select_encoding(
        request.headers.get("Accept-Encoding", ""),
        gzip_available=entry.compress_type == ZIP_DEFLATED and callable(getattr(os, "pread", None)),
    )
    return (GzipMember(archive, entry) if encoding == "gzip" else None), True
