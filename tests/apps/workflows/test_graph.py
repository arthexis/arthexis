from copy import deepcopy

import pytest

from apps.configuration.codec import ConfigurationError
from apps.workflows.graph import edge_for, validate_graph


SUBJECT = {"schema_version": 1, "kind": "record", "fields": [
    {"id": "ready", "type": "boolean"},
]}
GRAPH = {
    "schema_version": 1, "subject": {"definition": "work", "revision": 1},
    "start": "review",
    "steps": {
        "review": {"kind": "decision", "edges": {
            "approve": {"target": "wait", "guard": {"field": "ready", "equals": True}},
            "reject": {"target": "failed"},
        }},
        "wait": {"kind": "wait", "edges": {"continue": {"target": "done"}}},
        "done": {"kind": "terminal", "result": "success"},
        "failed": {"kind": "terminal", "result": "failure"},
    },
}


def test_guard_and_named_outcomes():
    assert validate_graph(GRAPH, SUBJECT) == GRAPH
    assert edge_for(GRAPH, "review", "approve", {"ready": True}) == "wait"
    for values in ({}, {"ready": False}):
        with pytest.raises(ConfigurationError):
            edge_for(GRAPH, "review", "approve", values)


@pytest.mark.parametrize("defect", ["cycle", "unreachable", "unknown", "type", "action", "terminal"])
def test_invalid_graph(defect):
    graph = deepcopy(GRAPH)
    if defect == "cycle":
        graph["steps"]["wait"]["edges"]["continue"]["target"] = "review"
    elif defect == "unreachable":
        graph["steps"]["orphan"] = {"kind": "terminal", "result": "success"}
    elif defect == "unknown":
        graph["steps"]["review"]["edges"]["approve"]["target"] = "missing"
    elif defect == "type":
        graph["steps"]["review"]["edges"]["approve"]["guard"]["equals"] = 1
    elif defect == "action":
        graph["steps"]["wait"]["kind"] = "action"
    else:
        graph["steps"]["done"]["result"] = "invalid"
    with pytest.raises(ConfigurationError):
        validate_graph(graph, SUBJECT)


def test_malformed_terminal_result_is_configuration_error():
    graph = deepcopy(GRAPH)
    graph["steps"]["done"]["result"] = []
    with pytest.raises(ConfigurationError):
        validate_graph(graph, SUBJECT)
