"""The calls the page's worker makes into Python. Everything crosses as JSON strings."""

import json
import os

from compact import decode, is_compact
from diff import diff_states, parse_plan
from parser_core import StateError, graph_of, load_json
from report import changes, markdown
from risk import risks
from views import Index, layers, mark_implied

_index = Index({"nodes": [], "edges": []})
_representative: dict[str, str] = {}  # for the view currently on screen


def load(text: str, other: str | None = None) -> str:
    """Load a state or a plan; with `other`, diff the state `text` against it."""
    global _index
    _index = Index({"nodes": [], "edges": []})  # release the previous graph first
    if other is not None:
        graph, kind = diff_states(text, other), "diff"
    else:
        data = load_json(text)
        if is_compact(data):
            graph, kind = decode(data)
        elif isinstance(data, dict) and "format_version" in data:
            graph, kind = parse_plan(text), "plan"
        else:
            graph, kind = graph_of(data), "state"
        del data
    _index = Index(graph)
    summary: dict[str, int] = {}
    for node in graph["nodes"]:
        if "status" in node:
            summary[node["status"]] = summary.get(node["status"], 0) + 1
    return json.dumps(
        {
            "kind": kind,
            "resources": len(graph["nodes"]),
            "dependencies": len(graph["edges"]),
            "summary": summary,
        }
    )


def load_files(first: str, second: str | None = None) -> str:
    """Like load, reading from files, which are deleted once read."""
    texts = []
    for name in filter(None, (first, second)):
        try:
            with open(name, encoding="utf-8-sig") as file:
                texts.append(file.read())
        except UnicodeDecodeError as error:
            raise StateError(f"Not a UTF-8 text file: {error.reason}") from error
        finally:
            os.remove(name)
    return load(*texts)


def view(path: str, only_changes: bool, kind_of: str = "", focus: str = "") -> str:
    global _representative
    result = _index.view(path, only_changes, kind_of, focus)
    _representative = result.pop("representative")
    result["layers"] = layers(result)
    mark_implied(result)
    return json.dumps(result)


def trace(resource_id: str) -> str:
    """Counts for the whole graph, and which nodes on screen are part of the lineage."""
    found = _index.lineage(resource_id)
    addresses = [resource_id, *found["ancestors"], *found["descendants"]]
    related = {_representative[a] for a in addresses if a in _representative}
    return json.dumps(
        {
            "ancestors": len(found["ancestors"]),
            "descendants": len(found["descendants"]),
            "related": sorted(related),
            "blast": _index.blast_radius(resource_id),
            "risks": risks(_index.nodes[resource_id]),
        }
    )


def search(text: str) -> str:
    return json.dumps(_index.search(text))


def report(text: str, status: str, sort: str, reverse: bool, limit: int = 500) -> str:
    rows = changes(_index.nodes.values(), text, status, sort, reverse)
    return json.dumps({"total": len(rows), "rows": rows[:limit]})


def report_markdown(text: str, status: str, sort: str, reverse: bool) -> str:
    return markdown(changes(_index.nodes.values(), text, status, sort, reverse))
