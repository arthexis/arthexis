"""Restore inert topology and verify archive-only technical history."""

from apps.configuration.codec import ConfigurationError
from apps.configuration.models import Record
from apps.nodes.models import Node, NodeLink
from arthexis.reconciliation.generation_ocpp import validate_ocpp
from django.db import connection

from .restore import _insert_revision


def restore_nodes(rows):
    for pk, item in rows.get("node", {}).items():
        # Retain the node's stable logical identity, not device enrollment.
        _insert_revision(Node, pk=pk, **{**item, "active": False})
    return {item["record"]: item["node"] for item in rows.get("extension", {}).values()}


def verify_native(rows, *, archive_only=False):
    nodes = {row.pk: {"identifier": row.identifier, "display_name": row.display_name, "role": row.role,
                      "active": row.active} for row in Node.objects.all()}
    expected = {pk: {**item, "active": False} for pk, item in rows.get("node", {}).items()}
    if nodes != expected or NodeLink.objects.exists():
        raise ConfigurationError("Imported node identity or authority differs.")
    extensions = dict(Record.objects.exclude(native_node=None).values_list("pk", "native_node_id"))
    if extensions != {item["record"]: item["node"] for item in rows.get("extension", {}).values()}:
        raise ConfigurationError("Imported node extension differs.")
    # A retired target cannot attest the old native projections. Keep the
    # immutable report and references, but require independent historical
    # custody verification rather than silently weakening the old contract.
    if not archive_only:
        raise ConfigurationError("Legacy native receipt requires historical custody verification.")
    validate_ocpp(rows["ocpp"], accounts=rows.get("account", {}))
    with connection.cursor() as cursor:
        if any(table.startswith("ocpp_") for table in connection.introspection.table_names(cursor)):
            raise ConfigurationError("Retired OCPP schema remains.")
