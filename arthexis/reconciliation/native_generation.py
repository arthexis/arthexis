"""Explicit native fixture normalization and independent historical validation.

This is a rehearsal of a generation-2 source into the current generation-2
target contract, not an actual new major release. Nothing in the archive is
runnable or grants authority.
"""

from datetime import datetime

from apps.configuration.codec import ConfigurationError, digest, loads
from apps.workflows.graph import status_for
from .generation import KINDS, TABLES, _reference, _shape

LEGACY_NATIVE_MAPPING = "native-fixture-2-to-2-v3"
NATIVE_MAPPING = "native-fixture-2-to-2-v4"
PURCHASE_NATIVE_MAPPING = "native-fixture-2-to-2-v5"
REVERSAL_NATIVE_MAPPING = "native-fixture-2-to-2-v6"
CONSUMPTION_NATIVE_MAPPING = "native-fixture-2-to-2-v7"
NATIVE_KINDS = KINDS + ("node", "extension", "group", "token", "settlement", "attribution",
                        "execution_event", "release", "publication", "repository", "issue", "demand", "pull", "domain", "tariff", "account", "ledger", "card", "authorization", "prior_import", "prior_reference", "auxiliary", "source")
NATIVE_TABLES = {**TABLES, **{"migration_" + kind: ("id", "document") for kind in NATIVE_KINDS if kind not in KINDS}}
TERMINAL = ("success", "failure", "cancelled")
ACTION_TERMINAL = ("succeeded", "failed", "cancelled")


def _require(condition, message):
    if not condition:
        raise ConfigurationError(message)


def _validate_groups(graphs, rows):
    workflows = rows["workflow"]
    groups, tokens, settlements = rows["group"], rows["token"], rows["settlement"]
    by_parent = {}
    by_group = {pk: {} for pk in groups}
    child_ids = set()
    for token in tokens.values():
        _shape(token, "group name instance")
        _reference(token["group"], groups)
        _reference(token["instance"], workflows)
        _require(type(token["name"]) is str and token["name"] not in by_group[token["group"]]
                 and token["instance"] not in child_ids, "Duplicate correlated token.")
        by_group[token["group"]][token["name"]] = token["instance"]
        child_ids.add(token["instance"])
    settled = {}
    for item in settlements.values():
        _shape(item, "group transition result evidence digest")
        _reference(item["group"], groups)
        _reference(item["transition"], rows["transition"])
        _require(item["group"] not in settled and item["result"] in TERMINAL
                 and digest(item["evidence"]) == item["digest"], "Invalid settlement identity or digest.")
        settled[item["group"]] = item
    for pk, group in groups.items():
        _shape(group, "parent node iteration opened")
        parent = _reference(group["parent"], workflows)
        opened = _reference(group["opened"], rows["transition"])
        graph = graphs[parent["revision"]]
        _require(graph["schema_version"] == 2 and opened["workflow"] == group["parent"]
                 and opened["outcome"] == "open-group" and opened["source"] == group["node"]
                 and opened["target"] == group["node"], "Invalid group opening.")
        node = graph["steps"][group["node"]]
        iteration = group["iteration"]
        _require(type(iteration) is int and 1 <= iteration <= node.get("count", 1)
                 and node["kind"] in ("fork", "loop", "subworkflow"), "Invalid group iteration.")
        refs = node["branches"] if node["kind"] == "fork" else {"iteration": node["revision"]}
        _require(refs.keys() == by_group[pk].keys(), "Incomplete child correlation.")
        expected = []
        for name, child_id in sorted(by_group[pk].items()):
            child = workflows[child_id]
            _require(child["revision"] == refs[name]["id"] and child["record"] == parent["record"]
                     and graphs[child["revision"]]["schema_version"] == 1, "Pinned child identity differs.")
            actions = [{"id": eid, "state": action["state"], "version": action["version"],
                        "fence": action["fence"], "intent__workflow_version": action["occurrence"]}
                       for eid, action in sorted(rows["execution"].items()) if action["workflow"] == child_id]
            expected.append({"name": name, "instance": child_id, "revision": child["revision"], "step": child["step"],
                             "status": child["status"], "version": child["version"], "executions": actions})
        settlement = settled.get(pk)
        if settlement:
            transition = rows["transition"][settlement["transition"]]
            _require(transition["workflow"] == group["parent"] and transition["sequence"] > opened["sequence"]
                     and settlement["evidence"] == expected
                     and all(t["status"] in TERMINAL and all(a["state"] in ACTION_TERMINAL for a in t["executions"])
                             for t in expected), "Settlement evidence differs from terminal tokens.")
            result = settlement["result"]
            inferred = ("failure" if any(t["status"] == "failure" for t in expected) else
                        "cancelled" if any(t["status"] == "cancelled" for t in expected) else "success")
            _require(result == ("cancelled" if transition["outcome"] == "cancel-parent" else inferred),
                     "Settlement result differs.")
        by_parent.setdefault(group["parent"], []).append((pk, group, settlement))
    return by_parent, child_ids


def _validate_routes(graphs, rows, by_parent, child_ids):
    for pk, workflow in rows["workflow"].items():
        graph = graphs[workflow["revision"]]
        history = sorted(((tid, t) for tid, t in rows["transition"].items() if t["workflow"] == pk),
                         key=lambda pair: pair[1]["sequence"])
        _require(len(history) == workflow["version"] and bool(history), "Incomplete workflow history.")
        openings = {group["opened"]: (gid, group) for gid, group, _ in by_parent.get(pk, [])}
        settlements = {settled["transition"]: (gid, group, settled) for gid, group, settled in by_parent.get(pk, []) if settled}
        _require(len(openings) == len(by_parent.get(pk, []))
                 and len(settlements) == sum(s is not None for _, _, s in by_parent.get(pk, [])),
                 "Duplicate correlation receipt.")
        previous, status, pending, counts = "", "active", None, {}
        for index, (tid, event) in enumerate(history, 1):
            target, result, outcome = event["target"], event["status"], event["outcome"]
            _require(event["sequence"] == index and event["source"] == previous and status in ("active", "cancelling")
                     and target in graph["steps"] and event["subject_version"] <= rows["record"][workflow["record"]]["version"],
                     "Discontinuous historical route.")
            if index == 1:
                valid = outcome == "start" and target == graph["start"] and result == status_for(graph, target)
            elif tid in openings:
                gid, group = openings[tid]
                count = counts.get(previous, 0) + 1
                valid = (pending is None and status == "active" and group["node"] == previous and group["iteration"] == count
                         and target == previous and result == "active" and outcome == "open-group")
                counts[previous], pending = count, gid
            elif tid in settlements:
                gid, group, settled = settlements[tid]
                node = graph["steps"][previous]
                valid = pending == gid and group["node"] == previous
                if outcome == "cancel-parent":
                    valid = valid and settled["result"] == "cancelled" and target == previous and result == "cancelled"
                else:
                    routing = graph["steps"][node["join"]] if node["kind"] == "fork" else node
                    expected = (previous if node["kind"] == "loop" and settled["result"] == "success"
                                and group["iteration"] < node["count"] else routing["edges"][settled["result"]]["target"])
                    valid = valid and status == "active" and outcome == "settle-" + settled["result"] and target == expected and result == status_for(graph, target)
                pending = None
            elif graph["schema_version"] == 2 and outcome == "drain-group":
                valid = pending is not None and target == previous and result in ("active", "cancelling") and not (status == "cancelling" and result != "cancelling")
            elif graph["schema_version"] == 2 and outcome == "drain-root":
                valid = pending is None and target == previous and status == "active" and result == "cancelling"
            elif (graph["schema_version"] == 2 and outcome == "cancel-parent") or (pk in child_ids and outcome == "@cancel"):
                valid = pending is None and target == previous and result == "cancelled" and index == len(history)
            else:
                node = graph["steps"][previous]
                edge = node.get("edges", {}).get(outcome)
                valid = pending is None and status == "active" and node["kind"] in ("wait", "decision") and edge is not None and edge["target"] == target and result == status_for(graph, target)
            _require(valid, "Invalid historical command or settlement.")
            previous, status = target, result
        _require(previous == workflow["step"] and status == workflow["status"]
                 and (pending is None or status in ("active", "cancelling")), "Historical workflow projection differs.")


def _fingerprint(value, *, optional=False):
    _require(type(value) is str and ((optional and value == "") or
             (len(value) == 64 and all(char in "0123456789abcdef" for char in value))), "Invalid historical digest.")


def _attribution(archive, rows):
    from .generation import _uuid
    from apps.workflows.action_registry import specification
    from apps.workflows.definitions import positive

    required = {(kind, pk) for kind in ("record", "transition", "execution", "execution_event", "release", "publication") for pk in rows[kind]}
    required |= {(kind, item["id"]) for kind in ("configuration", "workflows") for item in archive["snapshot"][kind]}
    shapes = {"configuration": "definition_id", "workflows": "definition_id subject_revision_id",
              "record": "definition_id", "transition": "request_digest approval_digest event_id",
              "execution": "subject_version action action_version effect provider approval_digest command_id intent_id input_digest",
              "execution_event": "event_id evidence_digest", "release": "event_id", "publication": "event_id"}
    seen, events, commands = {}, set(), set()
    for item in rows["attribution"].values():
        _shape(item, "kind id actors epoch time meta")
        kind = item["kind"]
        key = (kind, item["id"])
        _require(key in required and key not in seen and type(item["actors"]) is list
                 and len(item["actors"]) == (2 if kind in ("configuration", "workflows") else 1),
                 "Invalid historical actor reference.")
        for actor in item["actors"]:
            positive(actor)
        if kind in ("configuration", "record"):
            _require(item["epoch"] is None, "Unexpected historical owner epoch.")
        else:
            positive(item["epoch"])
        _require(type(item["time"]) is str, "Invalid historical timestamp.")
        if kind in ("record", "publication"):
            _require(item["time"] == "", "Unsupported historical timestamp.")
        else:
            stamp = datetime.fromisoformat(item["time"].replace("Z", "+00:00"))
            _require(item["time"].endswith("Z") and stamp.tzinfo is not None and stamp.utcoffset().total_seconds() == 0, "Noncanonical historical time.")
        meta = item["meta"]
        _shape(meta, shapes[kind])
        if "definition_id" in meta:
            positive(meta["definition_id"])
        if "subject_revision_id" in meta:
            positive(meta["subject_revision_id"])
        if "event_id" in meta:
            positive(meta["event_id"])
            _require(meta["event_id"] not in events, "Duplicate historical outbox reference.")
            events.add(meta["event_id"])
        if kind == "transition":
            _fingerprint(meta["request_digest"])
            _fingerprint(meta["approval_digest"], optional=True)
        elif kind == "execution":
            _uuid(meta["command_id"])
            _require(meta["command_id"] not in commands, "Duplicate historical action command.")
            commands.add(meta["command_id"])
            positive(meta["intent_id"])
            positive(meta["subject_version"])
            spec = specification(meta["action"], meta["action_version"])
            _require((spec.provider, spec.effect) == (meta["provider"], meta["effect"]), "Historical action contract differs.")
            _fingerprint(meta["approval_digest"])
            _fingerprint(meta["input_digest"])
        elif kind == "execution_event":
            _fingerprint(meta["evidence_digest"])
        seen[key] = item
    _require(seen.keys() == required, "Incomplete historical actor references.")
    schema_refs = {(row["key"], row["number"]): row["id"] for row in archive["snapshot"]["configuration"]}
    config_ids = {row["id"]: seen[("configuration", row["id"])]["meta"]["definition_id"] for row in archive["snapshot"]["configuration"]}
    for pk, row in rows["record"].items():
        _require(seen[("record", pk)]["meta"]["definition_id"] == config_ids[row["revision"]], "Record definition attribution differs.")
    for row in archive["snapshot"]["workflows"]:
        ref = loads(row["document"])["subject"]
        _require(seen[("workflows", row["id"])]["meta"]["subject_revision_id"] == schema_refs[(ref["definition"], ref["revision"])], "Workflow subject attribution differs.")
    for pk, row in rows["execution"].items():
        subject = rows["workflow"][row["workflow"]]["record"]
        _require(seen[("execution", pk)]["meta"]["subject_version"] <= rows["record"][subject]["version"], "Action subject version differs.")
    return seen


def validate_history(archive, rows):
    from .generation import _uuid
    from apps.workflows.definitions import positive

    schemas = {item["id"]: loads(item["document"]) for item in archive["snapshot"]["configuration"]}
    graphs = {item["id"]: loads(item["document"]) for item in archive["snapshot"]["workflows"]}
    _require(len(rows["source"]) == 1, "Native source manifest required.")
    source = next(iter(rows["source"].values()))
    _shape(source, "sha256 namespace counts excluded")
    _require(source["namespace"] == archive["source"]["namespace"], "Native source identity differs.")
    _require(type(source["sha256"]) is str and len(source["sha256"]) == 64 and all(c in "0123456789abcdef" for c in source["sha256"]), "Invalid native source hash.")
    _require(source["counts"] == {kind: len(items) for kind, items in rows.items() if kind != "source"}, "Native row counts differ.")
    _require(type(source["excluded"]) is dict and all(type(k) is str and type(v) is int and v >= 0 for k, v in source["excluded"].items()), "Invalid exclusion report.")
    nodes = set()
    for node in rows["node"].values():
        _shape(node, "identifier display_name role active")
        _require(type(node["identifier"]) is str and 1 <= len(node["identifier"]) <= 80 and node["identifier"] not in nodes
                 and type(node["display_name"]) is str and len(node["display_name"]) <= 120
                 and node["role"] in ("terminal", "satellite", "control", "watchtower") and type(node["active"]) is bool,
                 "Invalid native node identity.")
        nodes.add(node["identifier"])
    extensions, pairs = {}, set()
    for item in rows["extension"].values():
        _shape(item, "record node")
        record = _reference(item["record"], rows["record"])
        _reference(item["node"], rows["node"])
        pair = (next(r["key"] for r in archive["snapshot"]["configuration"] if r["id"] == record["revision"]), item["node"])
        _require(item["record"] not in extensions and pair not in pairs and schemas[record["revision"]]["kind"] == "node_extension", "Invalid node extension mapping.")
        extensions[item["record"]] = item["node"]
        pairs.add(pair)
    _require(extensions.keys() == {pk for pk, row in rows["record"].items() if schemas[row["revision"]]["kind"] == "node_extension"}, "Missing node extension identity.")
    for row in rows["execution"].values():
        _shape(row, "workflow occurrence invocation_id state version fence")
        positive(row["version"])
        _require(type(row["fence"]) is int and row["fence"] >= 0, "Invalid execution fence.")
    for pk, row in rows["execution"].items():
        events = sorted((e for e in rows["execution_event"].values() if e["execution"] == pk), key=lambda e: e["sequence"])
        _require(len(events) == row["version"] and bool(events), "Incomplete action history.")
        previous = None
        allowed = {None: ("queued",), "queued": ("claimed", "cancelled"), "claimed": ("claimed", "dispatching", "cancelled"),
                   "dispatching": ("uncertain", "accepted", "running", "succeeded", "failed"),
                   "uncertain": ("uncertain", "accepted", "running", "succeeded", "failed", "cancelled"),
                   "accepted": ("accepted", "running", "uncertain", "succeeded", "failed", "cancelled"),
                   "running": ("running", "uncertain", "succeeded", "failed", "cancelled")}
        fence = 0
        for seq, event in enumerate(events, 1):
            _shape(event, "execution sequence state fence reason")
            _require(event["sequence"] == seq and event["state"] in allowed.get(previous, ())
                     and event["fence"] == fence + (1 if event["state"] == "claimed" else 0), "Invalid action history.")
            previous, fence = event["state"], event["fence"]
        _require(previous == row["state"] and fence == row["fence"], "Action projection differs.")
    for event in rows["execution_event"].values():
        _reference(event["execution"], rows["execution"])
    by_parent, child_ids = _validate_groups(graphs, rows)
    _validate_routes(graphs, rows, by_parent, child_ids)
    # Original actors remain namespace-scoped numeric references, never accounts.
    attribution = _attribution(archive, rows)
    releases = sorted(rows["release"].items(), key=lambda pair: pair[1]["sequence"])
    previous = None
    from apps.recovery.bundle import verify_snapshot

    for seq, (pk, item) in enumerate(releases, 1):
        _shape(item, "sequence previous origin workflow snapshot digest")
        _require(item["sequence"] == seq and item["previous"] == previous and digest(item["snapshot"]) == item["digest"], "Invalid original release chain.")
        verify_snapshot(item["snapshot"], installed=False)
        _require(item["origin"] in (("bootstrap", "restore") if seq == 1 else ("publication", "rollback")), "Original release origin differs.")
        if item["origin"] == "publication":
            workflow = _reference(item["workflow"], rows["workflow"])
            _require(workflow["status"] == "success" and rows["record"][workflow["record"]]["values"] == {"release_digest": item["digest"]}, "Original publication approval differs.")
        else:
            _require(item["workflow"] is None, "Unexpected original release workflow.")
        previous = pk
    _require(bool(releases) and releases[-1][1]["digest"] == archive["source"]["release_digest"]
             and releases[-1][1]["sequence"] == archive["source"]["release"], "Original accepted release differs.")
    proposals = set()
    for pk, item in rows["publication"].items():
        _shape(item, "command_id instance base base_version snapshot digest request_digest")
        _uuid(item["command_id"])
        workflow = _reference(item["instance"], rows["workflow"])
        _reference(item["base"], rows["release"])
        positive(item["base_version"])
        verify_snapshot(item["snapshot"], installed=False)
        actor = attribution[("publication", pk)]
        _require(item["instance"] not in proposals and digest(item["snapshot"]) == item["digest"]
                 and rows["record"][workflow["record"]]["values"] == {"release_digest": item["digest"]}
                 and item["request_digest"] == digest({"version": item["base_version"], "digest": item["digest"],
                                                       "actor": actor["actors"][0], "epoch": actor["epoch"]}), "Original publication evidence differs.")
        proposals.add(item["instance"])
    _require(all(row["origin"] != "publication" or row["workflow"] in proposals for row in rows["release"].values()), "Missing original publication proposal.")
    repositories, issues = set(), set()
    for row in rows["repository"].values():
        _shape(row, "provider external_id name")
        positive(row["external_id"])
        key = (row["provider"], row["external_id"])
        _require(row["provider"] == "github-fixture-v1" and key not in repositories and type(row["name"]) is str and 1 <= len(row["name"]) <= 200, "Invalid native repository identity.")
        repositories.add(key)
    for row in rows["issue"].values():
        _shape(row, "provider external_id repository number title state")
        repo = _reference(row["repository"], rows["repository"])
        positive(row["external_id"])
        positive(row["number"])
        key = (row["provider"], row["external_id"])
        _require(row["provider"] == repo["provider"] and key not in issues and row["state"] in ("open", "closed") and type(row["title"]) is str and len(row["title"]) <= 256, "Invalid native issue identity.")
        issues.add(key)
    demands = set()
    for row in rows["demand"].values():
        _shape(row, "record kind")
        _reference(row["record"], rows["record"])
        _require(row["record"] not in demands and row["kind"] in ("proposal", "request"), "Invalid native demand identity.")
        demands.add(row["record"])
    for row in rows["external"].values():
        _require((row["provider"], row["repository_id"]) in repositories and (row["provider"], row["issue_id"]) in issues and row["record"] in demands, "External reference lacks native identity.")
        issue = next(item for item in rows["issue"].values() if (item["provider"], item["external_id"]) == (row["provider"], row["issue_id"]))
        _require(rows["repository"][issue["repository"]]["external_id"] == row["repository_id"], "External link repository differs.")
    pulls, numbers = set(), set()
    for row in rows["pull"].values():
        _shape(row, "repository external_id number")
        _reference(row["repository"], rows["repository"])
        positive(row["external_id"])
        positive(row["number"])
        key = (row["repository"], row["number"])
        _require(row["external_id"] not in pulls and key not in numbers, "Duplicate native pull identity.")
        pulls.add(row["external_id"])
        numbers.add(key)
    from .native_domains import validate as validate_domains

    validate_domains(archive, rows)
    from .generation_lineage import validate as validate_lineage

    validate_lineage(rows, namespace=archive["source"]["namespace"])
    from .generation_ocpp import validate_ocpp

    from .generation_energy import validate as validate_energy

    energy = validate_energy(rows)
    ocpp = validate_ocpp(rows["ocpp"], accounts=energy["account"])
    from .generation_auxiliary import validate as validate_auxiliary

    validate_auxiliary(rows, ocpp["charger"])
    from .generation_purchase import validate as validate_purchases

    validate_purchases(rows, namespace=archive["source"]["namespace"])
    for charger in ocpp["charger"].values():
        if charger["node"] is not None:
            _reference(charger["node"], rows["node"])
