"""Turn a Terraform state (format v4) into a dependency graph.

Runs both in CPython (tests) and in the browser via Pyodide, so stdlib only.
Resource attributes are never copied into the output: they often hold secrets.
"""

import json
import re

# An instance key on a module path, e.g. [0] or ["eu.west[1]"]
_INDEX = re.compile(r'\[(?:"(?:\\.|[^"\\])*"|\d+)\]')


class StateError(ValueError):
    """The input is not a Terraform state this tool understands."""


def parse_state(text: str) -> dict:
    """Return {"nodes": [...], "edges": [...]}, one node per resource block.

    An edge points from a dependency to the resource that depends on it.
    """
    try:
        state = json.loads(text)
    except json.JSONDecodeError as error:
        raise StateError(f"Not valid JSON: {error}") from error
    if not isinstance(state, dict) or state.get("version") != 4:
        raise StateError("Expected a Terraform state file with format version 4.")

    try:
        nodes: dict[str, dict] = {}
        dependencies: dict[str, set[str]] = {}
        for resource in state["resources"]:
            # State "dependencies" use addresses without instance keys, so match that.
            module = _INDEX.sub("", resource.get("module", ""))
            mode = resource["mode"]
            parts = [module, "data" if mode == "data" else "", resource["type"], resource["name"]]
            address = ".".join(part for part in parts if part)
            node = nodes.setdefault(
                address,
                {
                    "id": address,
                    "type": resource["type"],
                    "module": module,
                    "mode": mode,
                    "instances": 0,
                },
            )
            for instance in resource.get("instances", []):
                node["instances"] += 1
                dependencies.setdefault(address, set()).update(instance.get("dependencies", []))
    except (KeyError, TypeError, AttributeError) as error:
        raise StateError(f"Malformed state file: {error!r}") from error

    edges = [
        {"source": source, "target": target}
        for target, sources in sorted(dependencies.items())
        for source in sorted(sources)
        if source in nodes and source != target
    ]
    return {"nodes": list(nodes.values()), "edges": edges}


def lineage(graph: dict, resource_id: str) -> dict:
    """Return every transitive ancestor and descendant of a resource."""
    return {
        "ancestors": _reachable(graph["edges"], resource_id, "target", "source"),
        "descendants": _reachable(graph["edges"], resource_id, "source", "target"),
    }


def _reachable(edges: list[dict], start: str, near: str, far: str) -> list[str]:
    adjacent: dict[str, list[str]] = {}
    for edge in edges:
        adjacent.setdefault(edge[near], []).append(edge[far])
    seen: set[str] = set()
    stack = [start]
    while stack:
        for neighbour in adjacent.get(stack.pop(), []):
            if neighbour not in seen:
                seen.add(neighbour)
                stack.append(neighbour)
    seen.discard(start)
    return sorted(seen)
