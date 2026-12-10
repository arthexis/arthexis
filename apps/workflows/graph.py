"""Validate a bounded, declarative, sequential workflow graph."""

from apps.configuration.codec import ConfigurationError, canonical_json
from apps.configuration.schema import identifier, scalar, validate_document

TERMINALS = frozenset({"success", "failure", "cancelled"})
MAX_STEPS = 128


def _keys(value, required, optional=()):
    if type(value) is not dict or not set(required) <= value.keys() or (
        value.keys() - set(required) - set(optional)
    ):
        raise ConfigurationError("Invalid workflow object keys.")


def subject_reference(graph):
    """Return the exact configured subject type revision reference."""
    canonical_json(graph)
    _keys(graph, ("schema_version", "subject", "start", "steps"))
    if type(graph["schema_version"]) is not int or graph["schema_version"] not in (1, 2):
        raise ConfigurationError("Unsupported workflow schema version.")
    subject = graph["subject"]
    _keys(subject, ("definition", "revision"))
    identifier(subject["definition"])
    if type(subject["revision"]) is not int or subject["revision"] < 1:
        raise ConfigurationError("Invalid subject revision.")
    return subject


def validate_graph(graph, subject_document):
    """Reject invalid edges, unreachable steps and cycles before publication."""
    subject_reference(graph)
    if graph["schema_version"] != 1:
        raise ConfigurationError("Sequential engine requires schema v1.")
    fields = validate_document(subject_document)
    steps = graph["steps"]
    start = identifier(graph["start"])
    if type(steps) is not dict or not 1 <= len(steps) <= MAX_STEPS or start not in steps:
        raise ConfigurationError("Invalid workflow steps or start.")
    for key, step in steps.items():
        identifier(key)
        _keys(step, ("kind",), ("edges", "result"))
        kind = step["kind"]
        if kind == "terminal":
            if (
                step.keys() != {"kind", "result"}
                or type(step["result"]) is not str
                or step["result"] not in TERMINALS
            ):
                raise ConfigurationError("Invalid terminal step.")
            continue
        if kind not in ("decision", "wait") or step.keys() != {"kind", "edges"}:
            raise ConfigurationError("Unsupported workflow step kind.")
        edges = step["edges"]
        if type(edges) is not dict or not 1 <= len(edges) <= 32:
            raise ConfigurationError("Nonterminal step needs bounded named outcomes.")
        for outcome, edge in edges.items():
            identifier(outcome)
            _keys(edge, ("target",), ("guard",))
            target = identifier(edge["target"])
            if target not in steps:
                raise ConfigurationError("Unknown workflow edge target.")
            if "guard" in edge:
                guard = edge["guard"]
                _keys(guard, ("field", "equals"))
                field = identifier(guard["field"])
                if field not in fields or fields[field]["type"] == "relation":
                    raise ConfigurationError("Guard requires a known scalar field.")
                scalar(fields[field]["type"], guard["equals"])
    if steps[start]["kind"] == "terminal":
        raise ConfigurationError("Start must be a nonterminal step.")
    visited, active = set(), set()

    def visit(key):
        if key in active:
            raise ConfigurationError("Cycles are unsupported in sequential v1.")
        if key in visited:
            return
        active.add(key)
        for edge in steps[key].get("edges", {}).values():
            visit(edge["target"])
        active.remove(key)
        visited.add(key)

    visit(start)
    if visited != steps.keys():
        raise ConfigurationError("Unreachable workflow step.")
    return graph


def edge_for(graph, step, outcome, values):
    """Resolve one explicitly selected outcome; never infer a route."""
    if type(outcome) is not str:
        raise ConfigurationError("Invalid workflow outcome.")
    try:
        edge = graph["steps"][step]["edges"][outcome]
    except KeyError as exc:
        raise ConfigurationError("Outcome unavailable from current step.") from exc
    guard = edge.get("guard")
    if guard is not None and (
        guard["field"] not in values or values[guard["field"]] != guard["equals"]
    ):
        raise ConfigurationError("Workflow guard not satisfied.")
    return edge["target"]


def status_for(graph, step):
    """Derive active or terminal state from the pinned graph."""
    node = graph["steps"][step]
    return node["result"] if node["kind"] == "terminal" else "active"
