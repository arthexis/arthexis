"""Private mutually authenticated mail client; no generic URL from database."""
import json
import ssl
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, ProxyHandler, HTTPRedirectHandler, Request, build_opener

from django.conf import settings


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def configured():
    cfg = settings.GWAY_MAIL
    try:
        url = urlsplit(cfg["origin"])
    except ValueError:
        return False
    return bool(url.scheme == "https" and url.hostname and not url.username and not url.password
                and not url.path and not url.query and not url.fragment
                and all(cfg[k] for k in ("ca", "cert", "key")))


def request(path, payload=None, *, timeout=20):
    if not configured():
        raise RuntimeError("GWay Mail unavailable")
    cfg = settings.GWAY_MAIL
    context = ssl.create_default_context(cafile=cfg["ca"])
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cfg["cert"], cfg["key"])
    opener = build_opener(ProxyHandler({}), HTTPSHandler(context=context), NoRedirect())
    data = None if payload is None else json.dumps(payload).encode()
    req = Request(cfg["origin"] + path, data=data, headers={"Content-Type": "application/json"})
    with opener.open(req, timeout=timeout) as response:
        raw = response.read(4097)
        if len(raw) > 4096:
            raise RuntimeError("Invalid mail receipt")
        return json.loads(raw)


def submit(payload):
    return request("/v1/mail", payload)


def receipt(request_id):
    return request("/v1/mail/" + request_id)


def reachable():
    """Worker-only probe. No delivery, short timeout, no secret output."""
    import uuid
    rid = uuid.uuid4().hex
    try:
        return request("/v1/mail/" + rid, timeout=3) == {
            "request_id": rid, "state": "not_found",
        }
    except Exception:
        return False
