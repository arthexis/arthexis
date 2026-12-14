"""Explicit fixture generation mapping; no live source, cutover, or provider authority.

The real 1.x legacy graph remains owned by the existing reconciliation
importer. This bounded normalized fixture proves the next-generation
contract, without pretending to support unknown production schemas.
"""

import hashlib
import os
import sqlite3
import stat
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import UUID

from apps.configuration.codec import ConfigurationError, canonical_json, digest, loads
from apps.configuration.schema import validate_values
from apps.recovery import bundle
from apps.workflows.definitions import positive
from apps.workflows.graph import status_for

LEGACY_MAPPING = "normalized-fixture-1-to-2-v2"
MAPPING = "normalized-fixture-1-to-2-v4"
TARGET_GENERATION = 2
MAX_ROWS = 1024
MAX_FILE = 16 * 1024 * 1024
# Exact source-owned normalized fixture schema. No arbitrary tables/columns.
TABLES = {
    "base_schemageneration": ("generation",),
    "migration_archive": ("document",),
    "migration_record": ("id", "document"),
    "migration_workflow": ("id", "document"),
    "migration_transition": ("id", "document"),
    "migration_execution": ("id", "document"),
    "migration_external": ("id", "document"),
    "migration_ocpp": ("id", "document"),
}
KINDS = ("record", "workflow", "transition", "execution", "external", "ocpp")
LEGACY_EXTENDED_MAPPING = "normalized-fixture-1-to-2-v3"
EXTENDED_MAPPING = "normalized-fixture-1-to-2-v5"
EXTENDED_KINDS = KINDS + ("tariff", "account", "ledger", "card", "authorization")
EXTENDED_TABLES = {**TABLES, **{"migration_" + kind: ("id", "document") for kind in EXTENDED_KINDS if kind not in KINDS}}


def _shape(value, keys):
    if type(value) is not dict or value.keys() != set(keys.split()):
        raise ConfigurationError("Unsupported generation row shape.")


def _capture_bytes(path):
    # Open once, reject special files, hash exactly the bytes SQLite will see.
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_FILE:
            raise ConfigurationError("Bounded finalized capture required.")
        content = stream.read(MAX_FILE + 1)
        after = os.fstat(stream.fileno())
        if (len(content) != before.st_size or len(content) > MAX_FILE
                or (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                != (after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
            raise ConfigurationError("Source changed during capture.")
    return content


def _hash(path):
    return hashlib.sha256(_capture_bytes(path)).hexdigest()


def _sidecars(path):
    if any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise ConfigurationError("Finalized capture must not have SQLite sidecars.")


@contextmanager
def frozen_source(source, expected_sha256):
    path = Path(source).resolve(strict=True)
    _sidecars(path)
    content = _capture_bytes(path)
    if hashlib.sha256(content).hexdigest() != expected_sha256:
        raise ConfigurationError("Source capture digest changed.")
    # A private bounded snapshot eliminates path replacement and ABA races
    # between the hash and SQL reads. Never open the original in SQLite.
    with tempfile.TemporaryDirectory(prefix="arthexis-generation-") as directory:
        captured = Path(directory) / "source.sqlite3"
        captured.write_bytes(content)
        with closing(sqlite3.connect(captured.as_uri() + "?mode=ro&immutable=1", uri=True)) as connection:
            connection.execute("PRAGMA query_only=ON")
            connection.execute("PRAGMA trusted_schema=OFF")
            if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ConfigurationError("Source SQLite integrity failed.")
            yield connection
    _sidecars(path)
    if _hash(path) != expected_sha256:
        raise ConfigurationError("Source capture digest changed.")


def _uuid(value):
    try:
        if type(value) is not str or str(UUID(value)) != value:
            raise ValueError
    except (ValueError, TypeError, AttributeError) as exc:
        raise ConfigurationError("Invalid historical invocation identity.") from exc


def _rows(connection, kind):
    table = "migration_" + kind  # internal closed enum only
    rows = connection.execute(f"SELECT id, document FROM {table} ORDER BY id LIMIT ?", (MAX_ROWS + 1,)).fetchall()
    if len(rows) > MAX_ROWS:
        raise ConfigurationError("Generation row budget exceeded.")
    result = {}
    for pk, document in rows:
        positive(pk)
        if pk in result:
            raise ConfigurationError("Duplicate source identity.")
        result[pk] = loads(document)
    return result


def _reference(value, rows):
    positive(value)
    if value not in rows:
        raise ConfigurationError("Missing source dependency.")
    return rows[value]


def _validate(archive, rows, *, native=False):
    schemas = {item["id"]: loads(item["document"]) for item in archive["snapshot"]["configuration"]}
    graphs = {item["id"]: loads(item["document"]) for item in archive["snapshot"]["workflows"]}
    schema_refs = {(item["key"], item["number"]): item["id"] for item in archive["snapshot"]["configuration"]}
    for row in rows["record"].values():
        _shape(row, "revision version values relations")
        positive(row["version"])
        schema = _reference(row["revision"], schemas)
        if schema["kind"] != "record" and not native:
            raise ConfigurationError("Native node extension mapping is unavailable.")
        normalized = validate_values(schema, row["values"], row["relations"])
        if normalized != row["values"]:
            raise ConfigurationError("Record normalization would alter historical values.")
        fields = {field["id"]: field for field in schema["fields"]}
        for key, target in row["relations"].items():
            other = _reference(target, rows["record"])
            ref = fields[key]["target"]
            if other["revision"] != schema_refs[(ref["definition"], ref["revision"])]:
                raise ConfigurationError("Historical relation revision mismatch.")
    by_workflow = {pk: [] for pk in rows["workflow"]}
    for pk, row in rows["workflow"].items():
        _shape(row, "revision record version step status")
        graph = _reference(row["revision"], graphs)
        record = _reference(row["record"], rows["record"])
        ref = graph["subject"]
        if record["revision"] != schema_refs[(ref["definition"], ref["revision"])] or (graph["schema_version"] != 1 and not native):
            raise ConfigurationError("Only exact sequential historical workflow mapping supported.")
        positive(row["version"])
        if type(row["step"]) is not str or row["step"] not in graph["steps"]:
            raise ConfigurationError("Unknown historical step.")
    for row in rows["transition"].values():
        _shape(row, "workflow sequence source target outcome status subject_version command_id")
        _reference(row["workflow"], rows["workflow"])
        positive(row["sequence"])
        positive(row["subject_version"])
        _uuid(row["command_id"])
        if any(type(row[key]) is not str for key in ("source", "target", "outcome", "status")):
            raise ConfigurationError("Invalid historical transition scalar.")
        by_workflow[row["workflow"]].append(row)
    commands = [row["command_id"] for row in rows["transition"].values()]
    if len(set(commands)) != len(commands):
        raise ConfigurationError("Duplicate transition command identity.")
    for pk, row in rows["workflow"].items():
        graph = graphs[row["revision"]]
        if native:
            continue  # native correlation/route validation checks every instance below
        history = sorted(by_workflow[pk], key=lambda item: item["sequence"])
        previous, status = "", "active"
        if len(history) != row["version"] or not history:
            raise ConfigurationError("Incomplete transition history.")
        for sequence, event in enumerate(history, 1):
            if (event["sequence"] != sequence or event["source"] != previous or status != "active"
                    or event["target"] not in graph["steps"]
                    or event["subject_version"] > rows["record"][row["record"]]["version"]):
                raise ConfigurationError("Historical transition conflicts.")
            if sequence == 1:
                valid = event["outcome"] == "start" and event["target"] == graph["start"]
            else:
                edge = graph["steps"][previous].get("edges", {}).get(event["outcome"])
                valid = edge is not None and edge["target"] == event["target"]
            status = status_for(graph, event["target"])
            if not valid or event["status"] != status:
                raise ConfigurationError("Invalid historical route.")
            previous = event["target"]
        if previous != row["step"] or status != row["status"]:
            raise ConfigurationError("Historical workflow projection mismatch.")
    invocations, occurrences = set(), set()
    for row in rows["execution"].values():
        _shape(row, "workflow occurrence invocation_id state" + (" version fence" if native else ""))
        workflow = _reference(row["workflow"], rows["workflow"])
        positive(row["occurrence"])
        _uuid(row["invocation_id"])
        occurrence = (row["workflow"], row["occurrence"])
        if (row["occurrence"] > workflow["version"] or occurrence in occurrences
                or row["invocation_id"] in invocations
                or row["state"] not in ("queued", "claimed", "dispatching", "accepted", "running",
                                         "uncertain", "succeeded", "failed", "cancelled")):
            raise ConfigurationError("Ambiguous execution reference.")
        if row["state"] not in ("succeeded", "failed", "cancelled") and workflow["status"] not in ("active", "cancelling"):
            raise ConfigurationError("Terminal workflow contains unresolved execution.")
        occurrences.add(occurrence)
        invocations.add(row["invocation_id"])
    external = set()
    for row in rows["external"].values():
        _shape(row, "provider repository_id issue_id record")
        if row["provider"] != "github-fixture-v1":
            raise ConfigurationError("Unsupported external identity provider.")
        positive(row["repository_id"])
        positive(row["issue_id"])
        _reference(row["record"], rows["record"])
        key = (row["repository_id"], row["issue_id"], row["record"])
        if key in external:
            raise ConfigurationError("Duplicate external reference.")
        external.add(key)
    from .generation_ocpp import validate_ocpp

    ocpp = validate_ocpp(rows["ocpp"], accounts=rows.get("account", {}))
    if not native and any(row["node"] is not None for row in ocpp["charger"].values()):
        raise ConfigurationError("Generation-1 fixture has no native node identity mapping.")


def inspect(source, expected_sha256):
    """Read an already finalized capture with no journal/WAL and an independent hash."""
    try:
        with frozen_source(source, expected_sha256) as connection:
            tables = dict(connection.execute("SELECT name, type FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"))
            from .native_generation import NATIVE_MAPPING, PURCHASE_NATIVE_MAPPING, REVERSAL_NATIVE_MAPPING, CONSUMPTION_NATIVE_MAPPING, NATIVE_TABLES, NATIVE_KINDS, validate_history

            native = tables == {name: "table" for name in NATIVE_TABLES}
            extended = tables == {name: "table" for name in EXTENDED_TABLES}
            selected = NATIVE_TABLES if native else EXTENDED_TABLES if extended else TABLES
            if tables != {name: "table" for name in selected}:
                raise ConfigurationError("Unsupported source table, view, index or trigger; mapping required.")
            for table, columns in selected.items():
                actual = tuple(row[1] for row in connection.execute(f"PRAGMA table_info({table})"))
                if actual != columns:
                    raise ConfigurationError("Unsupported source column mapping.")
            source_generation = 2 if native else 1
            if connection.execute("SELECT generation FROM base_schemageneration").fetchall() != [(source_generation,)]:
                raise ConfigurationError("Source generation differs from mapping.")
            archives = connection.execute("SELECT document FROM migration_archive LIMIT 2").fetchall()
            if len(archives) != 1:
                raise ConfigurationError("Exactly one accepted artifact archive required.")
            document = archives[0][0]
            archive = bundle.verify_envelope(document, loads(document)["digest"])
            rows = {kind: _rows(connection, kind) for kind in (NATIVE_KINDS if native else EXTENDED_KINDS if extended else KINDS)}
            if sum(map(len, rows.values())) > MAX_ROWS:
                raise ConfigurationError("Aggregate row budget exceeded.")
            from .generation_energy import validate as validate_energy

            validate_energy(rows)
            _validate(archive, rows, native=native)
            if native:
                validate_history(archive, rows)
    except (sqlite3.DatabaseError, KeyError, TypeError, ValueError) as exc:
        raise ConfigurationError("Source capture rejected by mapping contract.") from exc
    from .generation_purchase import entries as purchase_entries, validate as validate_purchases

    if not native:
        validate_purchases(rows)
    from .generation_reversal import entries as reversal_entries
    from .generation_consumption import entries as consumption_entries

    counts = {kind: len(items) for kind, items in rows.items()}
    fingerprints = {kind: digest([[pk, digest(row)] for pk, row in items.items()]) for kind, items in rows.items()}
    report = {"mapping": (CONSUMPTION_NATIVE_MAPPING if consumption_entries(rows) else REVERSAL_NATIVE_MAPPING if reversal_entries(rows) else PURCHASE_NATIVE_MAPPING if purchase_entries(rows) else NATIVE_MAPPING) if native else EXTENDED_MAPPING if extended else MAPPING, "source_generation": source_generation, "target_generation": TARGET_GENERATION,
              "source_sha256": expected_sha256, "archive_digest": archive["digest"],
              "release_digest": archive["source"]["release_digest"], "source_namespace": archive["source"]["namespace"],
              "counts": counts, "digests": fingerprints,
              "uncertain_references": sum(row["state"] in ("dispatching", "accepted", "running", "uncertain")
                                          for row in rows["execution"].values()),
              "dispatch": False, "cutover_authorized": False}
    return report, archive, rows
