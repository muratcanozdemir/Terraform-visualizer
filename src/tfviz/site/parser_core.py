"""Turn a Terraform state (format v4) into a dependency graph.

Runs both in CPython (tests) and in the browser via Pyodide, so stdlib only.
Resource attributes are never copied into the output: they often hold secrets.
"""

import json
import re

# An instance key on a module path, e.g. [0] or ["eu.west[1]"]
_INDEX = re.compile(r'\[(?:"(?:\\.|[^"\\])*"|\d+)\]')


class StateError(ValueError):
    """The input is not a Terraform state or plan this tool understands."""


def load_json(text: str):
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise StateError(f"Not valid JSON: {error}") from error


def strip_indexes(address: str) -> str:
    return _INDEX.sub("", address)


def address_of(module: str, mode: str, kind: str, name: str) -> str:
    parts = [module, "data" if mode == "data" else "", kind, name]
    return ".".join(part for part in parts if part)


def parse_state(text: str) -> dict:
    """Return {"nodes": [...], "edges": [...]}, one node per resource block.

    An edge points from a dependency to the resource that depends on it.
    """
    return graph_of(load_json(text))


def graph_of(state) -> dict:
    """Like parse_state, for already decoded JSON."""
    if not isinstance(state, dict) or state.get("version") != 4:
        raise StateError("Expected a Terraform state file with format version 4.")

    try:
        nodes: dict[str, dict] = {}
        dependencies: dict[str, set[str]] = {}
        for resource in state["resources"]:
            # State "dependencies" use addresses without instance keys, so match that.
            module = strip_indexes(resource.get("module", ""))
            mode = resource["mode"]
            address = address_of(module, mode, resource["type"], resource["name"])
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
