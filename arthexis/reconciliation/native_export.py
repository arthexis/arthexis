"""Read a finalized disposable native SQLite capture into the explicit mapping.

No native application connection, ORM mutation, credential retrieval, or
provider invocation. Unsupported populated tables fail closed.
"""

import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from apps.configuration.codec import ConfigurationError, canonical_json, digest, loads
from apps.recovery import bundle
from .generation import MAX_ROWS, _hash, _validate, frozen_source
from .generation_ocpp import SHAPES
from .legacy_ocpp_schema import LEGACY_OCPP_COLUMNS
from .native_generation import NATIVE_KINDS, NATIVE_TABLES, validate_history

# Explicit extraction columns. Source users and provider ledgers are never
# selected. Historical actor IDs are opaque within the source namespace.
EXCLUDED = {
    "django_migrations", "django_content_type", "django_admin_log", "django_session",
    "auth_user", "auth_group", "auth_permission", "auth_user_groups", "auth_user_user_permissions",
    "auth_group_permissions", "governance_delegation", "governance_externalaccount",
    "governance_governanceevent", "events_eventenvelope",
    "workflows_fixturereceipt", "workflows_dispatchfixturegate", "workflows_dispatchfixturejob",
    "workflows_dispatchfixturereceipt", "ocpp_chargerconnection",
    "demand_webhookdelivery", "demand_pollreceipt", "demand_observation", "demand_pullobservation",
    "ocpp_inboundprotocolrequest",
}


def _time(value):
    if value is None:
        return None
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _decimal(value):
    if value is None:
        return None
    number = Decimal(str(value))
    if number != number.quantize(Decimal("0.0001")):
        raise ConfigurationError("Source decimal cannot be retained exactly.")
    return format(number, ".4f")


class Extractor:
    def __init__(self, connection):
        self.connection = connection
        connection.row_factory = sqlite3.Row
        self.tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if connection.execute("SELECT 1 FROM sqlite_master WHERE type IN (\'view\',\'trigger\') OR upper(sql) LIKE \'CREATE VIRTUAL TABLE%\' LIMIT 1").fetchone():
            raise ConfigurationError("Unsupported native source schema objects.")
        from django.apps import apps

        # Native mapping is explicitly against this installed graph. Unknown
        # columns in an otherwise recognized retained table are not safe to
        # ignore; intentionally omitted fields are known to this graph.
        self.known_columns = {model._meta.db_table: {field.column for field in model._meta.local_fields}
                              for model in apps.get_models()}
        self.known_columns.update({table: set(columns.split()) for table, columns in LEGACY_OCPP_COLUMNS.items()})
        # Missing tables are accepted only for the explicitly retired schema.
        retired_cards = self.connection.execute(
            "SELECT 1 FROM django_migrations WHERE app='cards' AND name='0005_retire_credentials'"
        ).fetchone() is not None
        retired_tag = self.connection.execute(
            "SELECT 1 FROM django_migrations WHERE app='energy' AND name='0004_retire_protocol_tag'"
        ).fetchone() is not None
        if retired_cards != retired_tag:
            raise ConfigurationError("Partially retired credential schema.")
        self.retired_cards = retired_cards
        legacy_cards = {
            "cards_cardcredential": set("id external_id label ocpp_id_tag active auto_learned user_id account_id created_at".split()),
            "cards_authorizationattempt": set("id card_id presented_id accepted reason occurred_at".split()),
        }
        if retired_cards:
            if self.tables.intersection(legacy_cards):
                raise ConfigurationError("Retired credential table remains.")
        else:
            self.known_columns.update(legacy_cards)
            self.known_columns["energy_customeraccount"].add("ocpp_id_tag")
        self.retired_ocpp = self.connection.execute(
            "SELECT 1 FROM django_migrations WHERE app='ocpp' AND name='0028_retire_protocol_models'"
        ).fetchone() is not None
        protocol_tables = {table for table in self.tables if table.startswith("ocpp_")}
        if self.retired_ocpp:
            if protocol_tables:
                raise ConfigurationError("Retired OCPP table remains.")
        elif protocol_tables != set(LEGACY_OCPP_COLUMNS):
            raise ConfigurationError("Legacy OCPP table inventory differs.")
        # Do not export a credit ledger without its authoritative receipt.
        if "energy_energypurchasereceipt" in self.tables and self.connection.execute(
                "SELECT 1 FROM energy_energypurchasereceipt LIMIT 1").fetchone():
            raise ConfigurationError("Purchase receipt recovery is not implemented; preserve original capture.")
        if self.connection.execute(
                "SELECT 1 FROM energy_ledgerentry WHERE source='energy.purchase.v1' LIMIT 1").fetchone():
            raise ConfigurationError("Purchase ledger requires receipt-aware recovery.")
        self.used = set()
        self.rows = {kind: {} for kind in NATIVE_KINDS}

    def select(self, table, fields):
        # Both arguments originate exclusively in the closed code-owned mapping.
        if table not in self.tables:
            raise ConfigurationError("Native source table unavailable: " + table)
        self.used.add(table)
        columns = fields.split()
        actual = {row[1] for row in self.connection.execute(f"PRAGMA table_info({table})")}
        if actual != self.known_columns.get(table) or not set(columns) <= actual:
            raise ConfigurationError("Native source column mapping differs: " + table)
        result = [dict(row) for row in self.connection.execute(
            "SELECT " + ",".join('"' + column + '"' for column in columns) + " FROM " + table + " ORDER BY " + columns[0] + " LIMIT ?", (MAX_ROWS + 1,),
        )]
        if len(result) > MAX_ROWS:
            raise ConfigurationError("Native table exceeds fixture budget.")
        return result

    def single(self, table, fields):
        rows = self.select(table, fields)
        if len(rows) != 1:
            raise ConfigurationError("Native singleton missing or ambiguous.")
        return rows[0]

    def put(self, kind, pk, data):
        if pk in self.rows[kind]:
            raise ConfigurationError("Duplicate native identity.")
        self.rows[kind][pk] = data

    def attribute(self, kind, pk, actors, epoch, time, meta=None):
        self.put("attribution", len(self.rows["attribution"]) + 1,
                 {"kind": kind, "id": pk, "actors": actors, "epoch": epoch, "time": _time(time) or "",
                  "meta": meta or {}})

    def archive(self):
        marker = self.single("base_schemageneration", "generation")
        owner = self.single("governance_ownerstate", "id context_namespace")
        state = self.single("recovery_recoverystate", "id active_id mode version")
        if marker["generation"] != 2 or owner["id"] != 1 or state["id"] != 1:
            raise ConfigurationError("Native fixture generation or authority marker differs.")
        from uuid import UUID

        namespace = str(UUID(owner["context_namespace"]))
        for row in self.select("recovery_release", "id sequence previous_id origin workflow_id snapshot digest actor_id owner_epoch created_at event_id"):
            pk = row["id"]
            self.put("release", pk, {"sequence": row["sequence"], "previous": row["previous_id"], "origin": row["origin"],
                                     "workflow": row["workflow_id"], "snapshot": loads(row["snapshot"]), "digest": row["digest"]})
            self.attribute("release", pk, [row["actor_id"]], row["owner_epoch"], row["created_at"], {"event_id": row["event_id"]})
        active = self.rows["release"].get(state["active_id"])
        if active is None or active["sequence"] != max(row["sequence"] for row in self.rows["release"].values()):
            raise ConfigurationError("Native active release pointer differs.")
        archive = bundle.envelope(active["snapshot"], {"namespace": namespace, "release": active["sequence"],
                                                        "release_digest": active["digest"]})
        bundle.verify_envelope(canonical_json(archive), archive["digest"])
        return archive

    def artifacts(self, archive):
        for kind, prefix, doc, time, epoch in (
            ("configuration", "configuration", "document", "published_at", False),
            ("workflows", "workflows", "graph", "created_at", True),
        ):
            defs = {row["id"]: row for row in self.select(prefix + ("_definition" if not epoch else "_workflowdefinition"),
                                                          "id key latest_revision")}
            fields = "id definition_id number " + doc + " digest reviewed_by_id published_by_id " + time
            if epoch:
                fields += " owner_epoch subject_revision_id"
            table = prefix + ("_revision" if not epoch else "_workflowrevision")
            actual = []
            for row in self.select(table, fields):
                definition = defs[row["definition_id"]]
                pk = row["id"]
                actual.append({"id": pk, "key": definition["key"], "number": row["number"],
                               "document": canonical_json(loads(row[doc])), "digest": row["digest"]})
                meta = {"definition_id": row["definition_id"]}
                if epoch:
                    meta["subject_revision_id"] = row["subject_revision_id"]
                self.attribute(kind, pk, [row["reviewed_by_id"], row["published_by_id"]],
                               row.get("owner_epoch"), row[time], meta)
            if actual != archive["snapshot"][kind]:
                raise ConfigurationError("Native published revisions outside accepted release.")
            for definition in defs.values():
                numbers = [row["number"] for row in actual if row["key"] == definition["key"]]
                if not numbers or max(numbers) != definition["latest_revision"]:
                    raise ConfigurationError("Unpublished or conflicting native definition head.")
        configs = {(row["key"], row["number"]): row["id"] for row in archive["snapshot"]["configuration"]}
        expected = {}
        for row in archive["snapshot"]["configuration"]:
            for field in loads(row["document"])["fields"]:
                if field["type"] == "relation":
                    ref = field["target"]
                    expected[(row["id"], field["id"])] = configs[(ref["definition"], ref["revision"])]
        deps = self.select("configuration_revisiondependency", "id revision_id field_id target_id")
        if len(deps) != len(expected) or {(r["revision_id"], r["field_id"]): r["target_id"] for r in deps} != expected:
            raise ConfigurationError("Native configuration pin ledger differs.")
        expected = set()
        for row in archive["snapshot"]["workflows"]:
            graph = loads(row["document"])
            meta = next(a["meta"] for a in self.rows["attribution"].values() if a["kind"] == "workflows" and a["id"] == row["id"])
            ref = graph["subject"]
            if meta["subject_revision_id"] != configs[(ref["definition"], ref["revision"])]:
                raise ConfigurationError("Native workflow subject pin differs.")
            for node in graph["steps"].values():
                refs = node.get("branches", {}).values() if node["kind"] == "fork" else ([node["revision"]] if node["kind"] in ("loop", "subworkflow") else [])
                expected.update((row["id"], ref["id"]) for ref in refs)
        deps = self.select("workflows_workflowrevisiondependency", "id parent_id child_id")
        if len(deps) != len(expected) or {(r["parent_id"], r["child_id"]) for r in deps} != expected:
            raise ConfigurationError("Native child pin ledger differs.")

    def operational(self):
        links = {}
        for row in self.select("configuration_recordlink", "id record_id field_id target_id"):
            fields = links.setdefault(row["record_id"], {})
            if row["field_id"] in fields:
                raise ConfigurationError("Duplicate native record link.")
            fields[row["field_id"]] = row["target_id"]
        for row in self.select("configuration_record", "id definition_id revision_id native_node_id version values updated_by_id"):
            pk = row["id"]
            self.put("record", pk, {"revision": row["revision_id"], "version": row["version"],
                                    "values": loads(row["values"]), "relations": links.pop(pk, {})})
            self.attribute("record", pk, [row["updated_by_id"]], None, None, {"definition_id": row["definition_id"]})
            if row["native_node_id"] is not None:
                self.put("extension", pk, {"record": pk, "node": row["native_node_id"]})
        if links:
            raise ConfigurationError("Orphan native record link.")
        for row in self.select("nodes_node", "id identifier display_name role active"):
            pk = row.pop("id")
            row["active"] = bool(row["active"])
            self.put("node", pk, row)
        for row in self.select("workflows_workflowinstance", "id revision_id subject_id version step status"):
            self.put("workflow", row["id"], {"revision": row["revision_id"], "record": row["subject_id"],
                                             "version": row["version"], "step": row["step"], "status": row["status"]})
        from uuid import UUID

        for row in self.select("workflows_transition", "id instance_id revision_id sequence source_step target_step outcome status subject_version command_id request_digest approval_digest actor_id owner_epoch event_id created_at"):
            pk = row["id"]
            if self.rows["workflow"][row["instance_id"]]["revision"] != row["revision_id"]:
                raise ConfigurationError("Native transition revision differs.")
            self.put("transition", pk, {"workflow": row["instance_id"], "sequence": row["sequence"], "source": row["source_step"],
                                       "target": row["target_step"], "outcome": row["outcome"], "status": row["status"],
                                       "subject_version": row["subject_version"], "command_id": str(UUID(row["command_id"]))})
            self.attribute("transition", pk, [row["actor_id"]], row["owner_epoch"], row["created_at"],
                           {key: row[key] for key in ("request_digest", "approval_digest", "event_id")})
        intents = {row["id"]: row for row in self.select("workflows_actionintent", "id instance_id workflow_version subject_version invocation_id command_id action action_version effect provider approval_digest actor_id owner_epoch created_at inputs")}
        for row in self.select("workflows_execution", "id intent_id state version fence"):
            pk = row["id"]
            intent = intents.pop(row["intent_id"])
            self.put("execution", pk, {"workflow": intent["instance_id"], "occurrence": intent["workflow_version"],
                                      "invocation_id": str(UUID(intent["invocation_id"])), "state": row["state"],
                                      "version": row["version"], "fence": row["fence"]})
            meta = {key: intent[key] for key in ("subject_version", "action", "action_version", "effect", "provider", "approval_digest")}
            meta.update(command_id=str(UUID(intent["command_id"])), intent_id=intent["id"], input_digest=digest(loads(intent["inputs"])))
            self.attribute("execution", pk, [intent["actor_id"]], intent["owner_epoch"], intent["created_at"], meta)
        if intents:
            raise ConfigurationError("Native action intent missing execution.")
        for row in self.select("workflows_executionevent", "id execution_id sequence state fence reason actor_id owner_epoch event_id created_at evidence"):
            pk = row["id"]
            self.put("execution_event", pk, {"execution": row["execution_id"], **{key: row[key] for key in ("sequence", "state", "fence", "reason")}})
            self.attribute("execution_event", pk, [row["actor_id"]], row["owner_epoch"], row["created_at"], {"event_id": row["event_id"], "evidence_digest": digest(loads(row["evidence"]))})
        for row in self.select("workflows_tokengroup", "id parent_id node iteration opened_id"):
            self.put("group", row["id"], {"parent": row["parent_id"], "node": row["node"], "iteration": row["iteration"], "opened": row["opened_id"]})
        for row in self.select("workflows_childtoken", "id group_id name instance_id"):
            self.put("token", row["id"], {"group": row["group_id"], "name": row["name"], "instance": row["instance_id"]})
        for row in self.select("workflows_groupsettlement", "id group_id transition_id result evidence digest"):
            self.put("settlement", row["id"], {"group": row["group_id"], "transition": row["transition_id"], "result": row["result"], "evidence": loads(row["evidence"]), "digest": row["digest"]})
        for row in self.select("recovery_publication", "id command_id instance_id base_id base_version snapshot digest request_digest actor_id owner_epoch event_id"):
            pk = row["id"]
            self.put("publication", pk, {"command_id": str(UUID(row["command_id"])), "instance": row["instance_id"], "base": row["base_id"],
                                        "base_version": row["base_version"], "snapshot": loads(row["snapshot"]), "digest": row["digest"], "request_digest": row["request_digest"]})
            self.attribute("publication", pk, [row["actor_id"]], row["owner_epoch"], None, {"event_id": row["event_id"]})

    def external(self):
        repos = {row["id"]: row for row in self.select("demand_repository", "id provider external_id name")}
        issues = {row["id"]: row for row in self.select("demand_issue", "id provider external_id repository_id number title state")}
        demands = {row["id"]: row for row in self.select("demand_demanditem", "id record_id kind")}
        for pk, row in repos.items():
            self.put("repository", pk, {key: row[key] for key in ("provider", "external_id", "name")})
        for pk, row in issues.items():
            self.put("issue", pk, {**{key: row[key] for key in ("provider", "external_id", "number", "title", "state")},
                                   "repository": row["repository_id"]})
        for pk, row in demands.items():
            self.put("demand", pk, {"record": row["record_id"], "kind": row["kind"]})
        for row in self.select("demand_issuelink", "id demand_id issue_id"):
            issue, demand = issues[row["issue_id"]], demands[row["demand_id"]]
            repo = repos[issue["repository_id"]]
            if repo["provider"] != issue["provider"]:
                raise ConfigurationError("Native external identity conflict.")
            self.put("external", row["id"], {"provider": issue["provider"], "repository_id": repo["external_id"],
                                             "issue_id": issue["external_id"], "record": demand["record_id"]})
        for row in self.select("demand_pullrequest", "id repository_id external_id number"):
            self.put("pull", row["id"], {"repository": row["repository_id"], "external_id": row["external_id"], "number": row["number"]})

    def ocpp(self):
        if self.retired_ocpp:
            return
        mapping = {"station": "ocpp_stationmodel", "charger": "ocpp_charger", "connector": "ocpp_connector",
                   "session": "ocpp_ocpptransaction", "meter": "ocpp_metervalue",
                   "profile": "ocpp_chargingprofile", "reservation": "ocpp_reservation",
                   "variable": "ocpp_chargervariable", "certificate": "ocpp_certificaterecord",
                   "notification": "ocpp_notificationrecord", "monitoring": "ocpp_monitoringrecord",
                   "status": "ocpp_operationalstatusrecord"}
        refs = {"station_model", "node", "charger", "connector", "transaction", "account"}
        for kind, table in mapping.items():
            fields = SHAPES[kind].split() + (["account"] if kind == "session" else [])
            columns = [field + "_id" if field in refs else field for field in fields]
            extra = {"station": ["integration_notes"]}.get(kind, [])
            for row in self.select(table, " ".join(["id", *columns, *extra])):
                if any(row[key] for key in extra):
                    raise ConfigurationError("Unsupported native OCPP credential association or notes.")
                data = {}
                for field, column in zip(fields, columns):
                    value = row[column]
                    if field in ("active", "historical", "mutable"):
                        value = bool(value)
                    elif field.endswith("_at"):
                        value = _time(value)
                    elif field in ("meter_start", "meter_stop", "energy_kwh", "value"):
                        value = _decimal(value)
                    data[field] = value
                self.put("ocpp", len(self.rows["ocpp"]) + 1, {"kind": kind, "id": row["id"], "data": data})

    def finish(self, sha256, archive):
        excluded = {}
        for table in sorted(self.tables - self.used):
            quoted = '"' + table.replace('"', '""') + '"'
            count = self.connection.execute("SELECT COUNT(*) FROM " + quoted).fetchone()[0]
            if count and table not in EXCLUDED:
                raise ConfigurationError("Unsupported populated native table: " + table)
            if count:
                excluded[table] = count
        self.put("source", 1, {"sha256": sha256, "namespace": archive["source"]["namespace"],
                                "counts": {kind: len(items) for kind, items in self.rows.items() if kind != "source"},
                                "excluded": excluded})
        if sum(map(len, self.rows.values())) > MAX_ROWS:
            raise ConfigurationError("Native capture exceeds aggregate fixture budget.")
        _validate(archive, self.rows, native=True)
        validate_history(archive, self.rows)
        return self.rows


def export_native(source, expected_sha256, destination, *, confirm_disposable_fixture=False):
    if confirm_disposable_fixture is not True:
        raise ConfigurationError("Explicit disposable native fixture confirmation required.")
    path = Path(destination)
    if path.exists() or path.is_symlink():
        raise ConfigurationError("New normalized capture path required.")
    try:
        with frozen_source(source, expected_sha256) as connection:
            if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise ConfigurationError("Native source foreign keys invalid.")
            extractor = Extractor(connection)
            archive = extractor.archive()
            extractor.artifacts(archive)
            extractor.operational()
            extractor.external()
            from .native_domains import extract

            extract(extractor, _time)
            from .generation_energy import extract as extract_energy

            extract_energy(extractor, _time)
            extractor.ocpp()
            from .generation_auxiliary import extract as extract_auxiliary

            extract_auxiliary(extractor, _time)
            from .generation_lineage import extract as extract_lineage

            extract_lineage(extractor, _time)
            rows = extractor.finish(expected_sha256, archive)
    except (sqlite3.DatabaseError, KeyError, ValueError, TypeError, InvalidOperation) as exc:
        raise ConfigurationError("Native source rejected by explicit mapping.") from exc
    # Publish only after verification; private staging and exclusive link
    # prevent a partly written archive from being treated as a valid backup.
    with tempfile.TemporaryDirectory(prefix=".generation-", dir=path.parent) as directory:
        staging = Path(directory) / "normalized.sqlite3"
        fd = os.open(staging, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
        with closing(sqlite3.connect(staging)) as connection:
            with connection:
                for table, fields in NATIVE_TABLES.items():
                    connection.execute("CREATE TABLE " + table + " (" + ",".join(
                        name + (" INTEGER PRIMARY KEY" if name == "id" else " INTEGER" if name == "generation" else " TEXT")
                        for name in fields) + ")")
                connection.execute("INSERT INTO base_schemageneration VALUES (2)")
                connection.execute("INSERT INTO migration_archive VALUES (?)", (canonical_json(archive),))
                for kind, items in rows.items():
                    connection.executemany("INSERT INTO migration_" + kind + " VALUES (?,?)",
                                           [(pk, canonical_json(data)) for pk, data in sorted(items.items())])
        fingerprint = _hash(staging)
        from .generation import inspect

        report, _, _ = inspect(staging, fingerprint)
        with staging.open("rb") as stream:
            os.fsync(stream.fileno())
        os.link(staging, path)
        parent = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
        return {**report, "plan_digest": digest(report)}
