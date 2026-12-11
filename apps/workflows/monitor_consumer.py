"""Dedicated Channels browser route; not an OCPP or MCP transport."""

import json
import re
from importlib import import_module
from urllib.parse import urlsplit

from channels.generic.websocket import WebsocketConsumer
from django.conf import settings
from django.contrib.auth import get_user
from django.core.exceptions import PermissionDenied
from django.db import OperationalError
from django.http import HttpRequest
from django.http.request import split_domain_port, validate_host

from apps.configuration.codec import ConfigurationError, loads
from apps.governance.services import GovernanceConflict

from .monitor import snapshot

CURSOR = re.compile(r"[0-9a-f]{64}")


def same_origin(scope):
    """Require one browser Origin and Host; validate only this monitor route."""
    headers = scope.get("headers", ())
    origins = [value for key, value in headers if key.lower() == b"origin"]
    hosts = [value for key, value in headers if key.lower() == b"host"]
    if len(origins) != 1 or len(hosts) != 1:
        return False
    try:
        host = hosts[0].decode("ascii").lower()
        origin = urlsplit(origins[0].decode("ascii"))
        domain, _ = split_domain_port(host)
        return bool(
            domain and validate_host(domain, settings.ALLOWED_HOSTS)
            and origin.scheme == {"ws": "http", "wss": "https"}.get(scope.get("scheme", "ws"))
            and origin.netloc.lower() == host
            and origin.username is None and not origin.path and not origin.query and not origin.fragment
        )
    except (ValueError, UnicodeError):
        return False


class WorkflowMonitorConsumer(WebsocketConsumer):
    """One instance per socket; only read sync messages, no commands.

    Session is loaded again for each sync; the cached Channels user is not
    sufficient after logout, session deletion or ownership recovery.
    """

    def _fresh_actor(self):
        if settings.SESSION_ENGINE != "django.contrib.sessions.backends.db":
            raise PermissionDenied("Monitor requires a revocable DB session.")
        session = self.scope.get("session")
        if session is None or not session.session_key:
            raise PermissionDenied("Session unavailable.")
        request = HttpRequest()
        engine = import_module(settings.SESSION_ENGINE)
        request.session = engine.SessionStore(session_key=session.session_key)
        actor = get_user(request)
        if not actor.is_authenticated or not actor.is_staff or actor.pk != self.scope["user"].pk:
            raise PermissionDenied("Session authority changed.")
        return actor

    def connect(self):
        self.closed = False
        if not same_origin(self.scope):
            self._close(4403)
            return
        try:
            self.instance_id = int(self.scope["url_route"]["kwargs"]["instance_id"])
            state = snapshot(actor=self._fresh_actor(), instance_id=self.instance_id)
            self.epoch = state["owner_epoch"]
        except (PermissionDenied, ConfigurationError):
            self._close(4403)
            return
        except (GovernanceConflict, OperationalError):
            self._close(1013)
            return
        self.accept()

    def _close(self, code):
        self.closed = True
        self.close(code=code)

    def receive(self, text_data=None, bytes_data=None):
        if self.closed:
            return
        try:
            if bytes_data is not None or type(text_data) is not str or len(text_data) > 512:
                raise ConfigurationError("Invalid sync.")
            message = loads(text_data)
            if (
                type(message) is not dict or message.keys() != {"type", "cursor", "request"}
                or message["type"] != "sync" or type(message["request"]) is not int
                or not 1 <= message["request"] <= 2**53 - 1
                or (message["cursor"] is not None and (
                    type(message["cursor"]) is not str or CURSOR.fullmatch(message["cursor"]) is None
                ))
            ):
                raise ConfigurationError("Invalid sync.")
        except ConfigurationError:
            self._close(4400)
            return
        try:
            state = snapshot(actor=self._fresh_actor(), instance_id=self.instance_id, expected_epoch=self.epoch)
        except PermissionDenied:
            self._close(4403)
            return
        except (ConfigurationError, GovernanceConflict, OperationalError):
            self._close(1013)
            return
        response = {"request": message["request"], "cursor": state["cursor"]}
        if message["cursor"] == state["cursor"]:
            response["type"] = "unchanged"
        else:
            response.update(type="snapshot", snapshot=state)
        # Snapshot has its own larger, explicitly bounded encoding budget.
        self.send(text_data=json.dumps(response, ensure_ascii=False, separators=(",", ":")))
