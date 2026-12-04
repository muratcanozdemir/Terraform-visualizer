"""The calls the page makes into Python. Everything crosses as JSON strings."""

import json

from diff import diff_states, parse_plan
from parser_core import lineage, load_json, parse_state
from views import layers, mark_implied, module_view

_graph: dict = {"nodes": [], "edges": []}


def load(text: str, other: str | None = None) -> str:
    """Load a state or a plan; with `other`, diff the state `text` against it."""
    global _graph
    if other is not None:
        _graph, kind = diff_states(text, other), "diff"
    else:
        data = load_json(text)
        if isinstance(data, dict) and "format_version" in data:
            _graph, kind = parse_plan(text), "plan"
        else:
            _graph, kind = parse_state(text), "state"
    summary: dict[str, int] = {}
    for node in _graph["nodes"]:
        if "status" in node:
            summary[node["status"]] = summary.get(node["status"], 0) + 1
    return json.dumps(
        {
            "kind": kind,
            "resources": len(_graph["nodes"]),
            "dependencies": len(_graph["edges"]),
            "summary": summary,
        }
    )


def view(path: str, only_changes: bool) -> str:
    result = module_view(_graph, path, only_changes)
    result["layers"] = layers(result)
    mark_implied(result)
    return json.dumps(result)


def trace(resource_id: str) -> str:
    return json.dumps(lineage(_graph, resource_id))
