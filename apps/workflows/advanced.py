"""Structured v2 graph validation and deterministic, effect-free simulation.

Advanced graphs pin sequential child revisions. Simulation has no provider adapter;
live parent commands use the same pinned structure and separate token occurrences.
"""

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.configuration.schema import identifier
from .graph import _keys, edge_for, subject_reference, validate_graph
from .models import WorkflowRevision

MAX_NODES = 32
MAX_TRACE = 160
MAX_LOOPS = 8
RESULTS = ("success", "failure", "cancelled")


def _pin(ref, subject, lookup=None):
    _keys(ref, ("id", "digest"))
    if type(ref["id"]) is not int or not 1 <= ref["id"] <= 2**53 - 1:
        raise ConfigurationError("Invalid subworkflow revision ID.")
    row = (lookup(ref["id"]) if lookup is not None else
           WorkflowRevision.objects.select_related("subject_revision").filter(pk=ref["id"]).first())
    if (row is None or row.subject_revision_id != subject.pk
            or row.graph.get("schema_version") != 1 or ref["digest"] != row.digest
            or digest(row.graph) != row.digest):
        raise ConfigurationError("Exact sequential subworkflow revision and subject required.")
    validate_graph(row.graph, subject.document)
    return row


def validate(graph, subject, *, lookup=None):
    """Compile structured control nodes to a bounded acyclic outer graph."""
    ref = subject_reference(graph)
    if graph["schema_version"] != 2 or ref != {"definition": subject.definition.key, "revision": subject.number}:
        raise ConfigurationError("Exact advanced subject revision required.")
    steps = graph["steps"]
    if type(steps) is not dict or not 1 <= len(steps) <= MAX_NODES:
        raise ConfigurationError("Invalid advanced step count.")
    start = identifier(graph["start"])
    if start not in steps:
        raise ConfigurationError("Unknown start.")
    pins, joins, forks, routes = {}, {}, {}, {}
    budget = len(steps)
    for key, node in steps.items():
        identifier(key)
        if type(node) is not dict:
            raise ConfigurationError("Invalid advanced node.")
        kind = node.get("kind")
        if kind == "terminal":
            _keys(node, ("kind", "result"))
            if node["result"] not in RESULTS:
                raise ConfigurationError("Invalid terminal result.")
            routes[key] = {}
            continue
        if kind in ("wait", "decision"):
            _keys(node, ("kind", "edges"))
            # Reuse v1 field/guard and outcome validation via the outer skeleton.
            routes[key] = node["edges"]
            continue
        if kind == "fork":
            _keys(node, ("kind", "branches", "join"))
            branches = node["branches"]
            if type(branches) is not dict or not 2 <= len(branches) <= 4:
                raise ConfigurationError("Fork requires two to four distinct branch tokens.")
            join = identifier(node["join"])
            if join in forks:
                raise ConfigurationError("Join must have exactly one correlated fork.")
            forks[join] = key
            for name, ref in branches.items():
                identifier(name)
                row = _pin(ref, subject, lookup)
                pins[row.pk] = row
                budget += len(row.graph["steps"]) + 2
            routes[key] = {"joined": {"target": join}}
            continue
        if kind == "join":
            _keys(node, ("kind", "fork", "edges"))
            joins[key] = identifier(node["fork"])
        elif kind in ("loop", "subworkflow"):
            _keys(node, ("kind", "revision", "edges") + (("count",) if kind == "loop" else ()))
            row = _pin(node["revision"], subject, lookup)
            pins[row.pk] = row
            count = node.get("count", 1)
            if type(count) is not int or not 1 <= count <= MAX_LOOPS:
                raise ConfigurationError("Loop count exceeds bound.")
            budget += count * (len(row.graph["steps"]) + 2)
        else:
            raise ConfigurationError("Unsupported advanced node.")
        edges = node["edges"]
        if type(edges) is not dict or edges.keys() != set(RESULTS):
            raise ConfigurationError("Explicit success, failure and cancellation routes required.")
        for edge in edges.values():
            _keys(edge, ("target",))
        routes[key] = edges
    if joins != forks or start in joins:
        raise ConfigurationError("Fork/join correlation mismatch.")
    for source, edges in routes.items():
        if type(edges) is not dict:
            raise ConfigurationError("Invalid named routes.")
        for edge in edges.values():
            if type(edge) is not dict:
                raise ConfigurationError("Invalid route.")
            target = identifier(edge.get("target"))
            if target in joins and joins[target] != source:
                raise ConfigurationError("Join cannot be entered outside its fork.")
    if budget > MAX_TRACE:
        raise ConfigurationError("Expanded graph exceeds simulation trace budget.")
    skeleton = {
        "schema_version": 1, "subject": graph["subject"], "start": start,
        "steps": {key: ({"kind": "terminal", "result": steps[key]["result"]}
                       if steps[key]["kind"] == "terminal"
                       else {"kind": "wait", "edges": edges})
                  for key, edges in routes.items()},
    }
    validate_graph(skeleton, subject.document)
    return pins


def simulate(graph, subject, values, choices):
    """Deterministic token simulation; choices are explicit occurrence outcomes.

    Branches are separate tokens scheduled round-robin in stable name order.
    Failure/cancellation cancels remaining siblings before exactly one join.
    No DB mutation, provider call, clock, or arbitrary code.
    """
    pins = validate(graph, subject)
    canonical_json(choices)
    if type(choices) is not dict or len(choices) > MAX_TRACE:
        raise ConfigurationError("Invalid simulation choices.")
    consumed, trace = set(), []

    def record(token, step, outcome):
        if len(trace) >= MAX_TRACE:
            raise ConfigurationError("Simulation trace budget exceeded.")
        trace.append([token, step, outcome])

    def choose(token, step, child):
        key = token + "/" + step
        if key not in choices or key in consumed:
            raise ConfigurationError("Missing or repeated occurrence choice: " + key)
        consumed.add(key)
        outcome = choices[key]
        if outcome == "@cancel":
            record(token, step, outcome)
            return None
        target = edge_for(child, step, outcome, values)
        record(token, step, outcome)
        return target

    def children(refs):
        # Each child has its own stable correlation token and revision pin.
        active = {token: [pins[ref["id"]].graph, pins[ref["id"]].graph["start"]]
                  for token, ref in sorted(refs.items())}
        for token, (_, step) in active.items():
            record(token, step, "@start")
        while active:
            for token in list(active):
                child, step = active[token]
                node = child["steps"][step]
                if node["kind"] == "terminal":
                    result = node["result"]
                    record(token, step, result)
                    del active[token]
                else:
                    target = choose(token, step, child)
                    if target is not None:
                        active[token][1] = target
                        continue
                    result = "cancelled"
                    del active[token]
                if result != "success":
                    for sibling, (_, position) in active.items():
                        record(sibling, position, "@sibling-cancel")
                    return result
        return "success"

    token, step = "root", graph["start"]
    joined = None
    while True:
        node = graph["steps"][step]
        kind = node["kind"]
        if kind == "terminal":
            result = node["result"]
            record(token, step, result)
            break
        if kind in ("wait", "decision"):
            target = choose(token, step, graph)
            if target is None:
                result = "cancelled"
                break
            step = target
        elif kind == "fork":
            record(token, step, "@fork")
            joined = children({step + ":" + name: ref for name, ref in node["branches"].items()})
            step = node["join"]
        elif kind == "join":
            if joined is None:
                raise ConfigurationError("Join without correlated tokens.")
            record(token, step, joined)
            step = node["edges"][joined]["target"]
            joined = None
        else:
            result = "success"
            for index in range(node.get("count", 1)):
                result = children({step + ":" + str(index + 1): node["revision"]})
                if result != "success":
                    break
            record(token, step, result)
            step = node["edges"][result]["target"]
    if consumed != choices.keys():
        raise ConfigurationError("Unused simulation choices.")
    return {"status": result, "trace": trace, "effects": False, "graph_digest": digest(graph)}
