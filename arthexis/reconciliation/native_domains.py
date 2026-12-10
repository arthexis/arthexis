"""Closed archival mapping for local procedural and deployment history.

These records are retained as source-scoped historical references, never
as active reservations, approvals, topology, or dispatch permissions.
Free-text override reasons and effect evidence are represented by digests.
"""

from apps.configuration.codec import ConfigurationError, digest, loads
from apps.workflows.definitions import positive

# Source columns and foreign references are code-owned, never configurable SQL.
SPECS = {
    "nodes_nodelink": ("source_id target_id relation created_at", {"source_id": "node", "target_id": "node"}),
    "demand_workspacepolicy": ("limit version", {}),
    "demand_workspaceentry": ("demand_id workflow_id created_at", {"demand_id": "demand", "workflow_id": "workflow"}),
    "demand_dependency": ("demand_id prerequisite_id active", {"demand_id": "demand", "prerequisite_id": "demand"}),
    "demand_reservation": ("demand_id command_id request_digest override_reason_digest owner_epoch created_at released_at", {"demand_id": "demand"}),
    "demand_workspaceevent": ("sequence operation actor_id owner_epoch evidence_digest event_id created_at", {}),
    "demand_package": ("demand_id record_id version", {"demand_id": "demand", "record_id": "record"}),
    "demand_packageline": ("package_id record_id", {"package_id": "demand_package", "record_id": "record"}),
    "demand_packagepull": ("line_id pull_id", {"line_id": "demand_packageline", "pull_id": "pull"}),
    "demand_packagedecision": ("package_id sequence kind actor_id owner_epoch evidence_digest event_id created_at", {"package_id": "demand_package"}),
    "deployments_fixtureobservation": ("delivery_id kind catalog catalog_digest target digest observed_at received_at", {}),
    "deployments_deploymentplan": ("command_id package_id digest document_digest actor_id owner_epoch event_id created_at", {"package_id": "demand_package"}),
    "deployments_planapproval": ("plan_id digest actor_id owner_epoch event_id created_at", {"plan_id": "deployments_deploymentplan"}),
    "deployments_deploymentdecision": ("execution_id plan_id kind digest actor_id owner_epoch event_id created_at", {"execution_id": "execution", "plan_id": "deployments_deploymentplan"}),
    "workflows_designerlayout": ("definition_id graph_digest version coordinates", {}),
    "workflows_simulationreceipt": ("revision_id subject_id subject_version command_id request_digest result_digest result actor_id owner_epoch event_id created_at", {"subject_id": "record"}),
}

# Extra source fields are only read for digest verification or safe normalization.
DERIVED = {
    "demand_reservation": {"override_reason_digest": "override_reason"},
    "demand_workspaceevent": {"evidence_digest": "evidence"},
    "deployments_deploymentplan": {"document_digest": "document"},
}
CHECKED = {
    "demand_packagedecision": ("evidence", "evidence_digest"),
    "deployments_fixtureobservation": ("payload", "digest"),
    "deployments_deploymentdecision": ("evidence", "digest"),
    "workflows_simulationreceipt": ("result", "result_digest"),
}
BOOL_FIELDS = {"active"}
JSON_FIELDS = {"coordinates", "result"}
UUID_FIELDS = {"command_id", "delivery_id"}


def _require(condition, message):
    if not condition:
        raise ConfigurationError(message)


def extract(extractor, time):
    from uuid import UUID

    for table, (spec, _) in SPECS.items():
        fields = spec.split()
        derived = DERIVED.get(table, {})
        columns = [derived.get(field, field) for field in fields]
        checked = CHECKED.get(table)
        if checked and checked[0] not in columns:
            columns.append(checked[0])
        for row in extractor.select(table, " ".join(["id", *columns])):
            data = {}
            for field in fields:
                value = row[derived.get(field, field)]
                if field in derived:
                    if field == "override_reason_digest":
                        value = digest(value)
                    else:
                        document = loads(value)
                        if field == "document_digest":
                            _require(digest(document["preview"]) == row["digest"], "Native deployment plan digest differs.")
                        value = digest(document)
                elif field in JSON_FIELDS:
                    value = loads(value)
                elif field.endswith("_at"):
                    value = time(value)
                elif field in BOOL_FIELDS:
                    _require(value in (0, 1), "Invalid native boolean.")
                    value = bool(value)
                elif field in UUID_FIELDS:
                    value = str(UUID(value))
                data[field] = value
            if checked:
                _require(digest(loads(row[checked[0]])) == row[checked[1]], "Native historical evidence digest differs.")
            extractor.put("domain", len(extractor.rows["domain"]) + 1, {"table": table, "id": row["id"], "data": data})


def validate(archive, rows):
    from datetime import datetime
    from .generation import _shape, _uuid
    from .native_generation import _fingerprint

    tables = {table: {} for table in SPECS}
    for item in rows["domain"].values():
        _shape(item, "table id data")
        table, pk = item["table"], item["id"]
        positive(pk)
        _require(table in SPECS and pk not in tables[table], "Unsupported or duplicate procedural historical identity.")
        spec, _ = SPECS[table]
        _shape(item["data"], spec)
        tables[table][pk] = item["data"]
    for table, items in tables.items():
        _, refs = SPECS[table]
        for data in items.values():
            for field, kind in refs.items():
                positive(data[field])
                _require(data[field] in (tables[kind] if kind in tables else rows[kind]), "Missing native procedural dependency.")
            for field, value in data.items():
                if field in refs:
                    continue
                if field in UUID_FIELDS:
                    _uuid(value)
                elif field.endswith("digest"):
                    _fingerprint(value)
                elif field.endswith("_at"):
                    if field == "released_at" and value is None:
                        continue
                    _require(type(value) is str and value.endswith("Z"), "Invalid native procedural timestamp.")
                    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
                    _require(stamp.tzinfo is not None and stamp.utcoffset().total_seconds() == 0, "Invalid native procedural timestamp.")
                elif field in BOOL_FIELDS:
                    _require(type(value) is bool, "Invalid native procedural boolean.")
                elif field in JSON_FIELDS:
                    _require(type(value) is dict, "Invalid native procedural document.")
                elif field.endswith("_id") or field in ("version", "sequence", "owner_epoch", "limit", "subject_version"):
                    positive(value)
                else:
                    _require(type(value) is str and len(value) <= 240, "Invalid native procedural metadata.")
    policies = tables["demand_workspacepolicy"]
    _require(not policies or (set(policies) == {1} and 1 <= policies[1]["limit"] <= 100), "Invalid historical workspace policy.")
    selected_demands, selected_workflows = set(), set()
    child_ids = {row["instance"] for row in rows["token"].values()}
    for data in tables["demand_workspaceentry"].values():
        demand, workflow = data["demand_id"], data["workflow_id"]
        _require(demand not in selected_demands and workflow not in selected_workflows and workflow not in child_ids
                 and rows["demand"][demand]["record"] == rows["workflow"][workflow]["record"], "Invalid historical workspace selection.")
        selected_demands.add(demand)
        selected_workflows.add(workflow)
    pairs, active = set(), {}
    for data in tables["demand_dependency"].values():
        pair = (data["demand_id"], data["prerequisite_id"])
        _require(pair[0] != pair[1] and pair not in pairs, "Invalid historical dependency.")
        pairs.add(pair)
        if data["active"]:
            active.setdefault(pair[0], set()).add(pair[1])
    for root in active:
        visited, stack = set(), list(active[root])
        while stack:
            node = stack.pop()
            _require(node != root, "Historical dependency cycle.")
            if node not in visited:
                visited.add(node)
                stack.extend(active.get(node, ()))
    reservations, commands = set(), set()
    for data in tables["demand_reservation"].values():
        _require(data["command_id"] not in commands, "Duplicate historical reservation command.")
        commands.add(data["command_id"])
        if data["released_at"] is None:
            _require(data["demand_id"] not in reservations, "Duplicate historical active reservation.")
            reservations.add(data["demand_id"])
    workspace_events = sorted(data["sequence"] for data in tables["demand_workspaceevent"].values())
    _require(workspace_events == list(range(1, len(workspace_events) + 1)), "Incomplete historical workspace ledger.")
    package_records = set()
    for data in tables["demand_package"].values():
        _require(data["record_id"] not in package_records, "Duplicate historical package record.")
        package_records.add(data["record_id"])
    line_records, links, decisions = set(), set(), set()
    for data in tables["demand_packageline"].values():
        _require(data["record_id"] not in line_records, "Duplicate historical package line.")
        line_records.add(data["record_id"])
    for data in tables["demand_packagepull"].values():
        key = (data["line_id"], data["pull_id"])
        _require(key not in links, "Duplicate historical package pull.")
        links.add(key)
    for data in tables["demand_packagedecision"].values():
        key = (data["package_id"], data["sequence"])
        _require(key not in decisions and data["sequence"] <= tables["demand_package"][data["package_id"]]["version"],
                 "Invalid historical package decision.")
        decisions.add(key)
    approved = set()
    for data in tables["deployments_planapproval"].values():
        plan = data["plan_id"]
        _require(plan not in approved and data["digest"] == tables["deployments_deploymentplan"][plan]["digest"], "Invalid historical deployment approval.")
        approved.add(plan)
    workflows = {item["id"]: item for item in archive["snapshot"]["workflows"]}
    attribution = {(item["kind"], item["id"]): item for item in rows["attribution"].values()}
    definitions = {attribution[("workflows", pk)]["meta"]["definition_id"] for pk in workflows}
    for data in tables["workflows_designerlayout"].values():
        _require(data["definition_id"] in definitions, "Missing historical designer definition.")
        for point in data["coordinates"].values():
            _require(type(point) is list and len(point) == 2 and all(type(v) is int and 0 <= v <= 16000 for v in point),
                     "Invalid historical layout coordinate.")
    for data in tables["workflows_simulationreceipt"].values():
        _require(data["revision_id"] in workflows and data["subject_version"] <= rows["record"][data["subject_id"]]["version"]
                 and digest(data["result"]) == data["result_digest"] and data["result"].get("effects") is False
                 and data["result"].get("graph_digest") == workflows[data["revision_id"]]["digest"], "Invalid historical simulation receipt.")
    return tables
