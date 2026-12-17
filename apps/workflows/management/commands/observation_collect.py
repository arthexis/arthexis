"""Private observation collector over the already trusted ABB OS boundary."""
import json
import os
import pwd
import socket
import sys

from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError

from apps.configuration.codec import canonical_json
from apps.governance.models import OwnerState
from apps.workflows import observation_refresh as refresh


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate observation field.")
        result[key] = value
    return result


def _constant(value):
    raise ValueError("Invalid observation number.")


def _payload():
    raw = sys.stdin.read(refresh.MAX_REPLY_BYTES + 1025)
    if len(raw.encode("utf-8")) > refresh.MAX_REPLY_BYTES + 1024:
        raise ValueError("Observation input too large.")
    data = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_constant)
    if type(data) is not dict:
        raise ValueError("Invalid observation input.")
    return data


def _local_boundary():
    # SSH and sudo authenticate the existing collector OS access before
    # launching manage.py. The owner flags are fences, NOT credentials.
    # As for the existing repository collector, authorized ABB shell/service
    # account operators are inside this trusted boundary.
    return (socket.gethostname().split(".")[0] == "ocpp-abb-1"
            and os.geteuid() != 0
            and pwd.getpwuid(os.geteuid()).pw_name == "arthexis")


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("phase", choices=("pending", "plan", "finish"))
        parser.add_argument("--owner-id", type=int, required=True)
        parser.add_argument("--owner-epoch", type=int, required=True)
        parser.add_argument("--confirm-local-operator", action="store_true")
        parser.add_argument("--after-id", type=int, default=0)

    def handle(self, *args, **opts):
        try:
            if not opts["confirm_local_operator"] or not _local_boundary():
                raise PermissionDenied
            owner = OwnerState.objects.select_related("owner").get(pk=1)
            if (owner.owner_id, owner.epoch) != (opts["owner_id"], opts["owner_epoch"]):
                raise PermissionDenied
            kw = {"actor": owner.owner, "owner_epoch": opts["owner_epoch"]}
            phase = opts["phase"]
            if phase == "pending":
                result = refresh.collector_page(**kw, after_id=opts["after_id"])
            else:
                if opts["after_id"] != 0:
                    raise ValueError("Unexpected cursor.")
                data = _payload()
                if phase == "plan":
                    result = refresh.collector_plan(**kw, hint=data)
                elif set(data) == {"association", "execution_id", "expected_tail", "receipt"}:
                    result = refresh.accept_collector_receipt(**kw, **data)
                else:
                    raise ValueError("Invalid collector receipt.")
            self.stdout.write(canonical_json(result))
        except (PermissionDenied, OwnerState.DoesNotExist, ValueError, TypeError,
                KeyError, RecursionError, OSError):
            raise CommandError("Observation collection unavailable.") from None
