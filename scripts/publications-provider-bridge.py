#!/usr/bin/python3
"""Fixed node-provider bridge to the private Arthexis service identity."""
import json
import os
from pathlib import Path
import socket
import stat
import sys

SOCKET = Path("/run/arthexis-publications.sock")
LIMIT = 65536


def bridge(connection, source, sink, *, revision, principal, scope):
    hello = json.dumps({"revision": revision, "principal": principal, "scope": scope})
    connection.sendall(hello.encode() + b"\n")
    with connection.makefile("rb") as replies:
        while True:
            line = source.readline(LIMIT + 1)
            if not line or len(line) > LIMIT or not line.endswith(b"\n"):
                return
            request = json.loads(line)
            connection.sendall(line)
            if "id" not in request:
                continue
            reply = replies.readline(256 * 1024 + 1)
            if not reply or len(reply) > 256 * 1024 or not reply.endswith(b"\n"):
                raise RuntimeError("Publications provider unavailable")
            sink.write(reply)
            sink.flush()


def main():
    if len(sys.argv) != 1:
        raise SystemExit(2)
    revision = Path(__file__).resolve().parents[2].name
    info = SOCKET.lstat()
    if not stat.S_ISSOCK(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o660:
        raise SystemExit("Publications socket unavailable")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(12)
        connection.connect(str(SOCKET))
        bridge(connection, sys.stdin.buffer, sys.stdout.buffer, revision=revision,
               principal=os.environ.get("GWAY_PROVIDER_PRINCIPAL"),
               scope=os.environ.get("GWAY_PROVIDER_SCOPE"))


if __name__ == "__main__":
    main()
