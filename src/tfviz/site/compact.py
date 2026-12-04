"""A small file format for a graph, so large states can be preprocessed outside the browser.

Repeated strings are stored once and edges refer to nodes by position.
"""

from parser_core import StateError, address_of

FORMAT = "tfviz-graph"


def encode(graph: dict, kind: str) -> dict:
    modules: dict[str, int] = {}
    types: dict[str, int] = {}
    positions: dict[str, int] = {}
    nodes = []
    for node in graph["nodes"]:
        positions[node["id"]] = len(nodes)
        row = [
            modules.setdefault(node["module"], len(modules)),
            node["mode"],
            types.setdefault(node["type"], len(types)),
            node["id"].rsplit(".", 1)[1],
            node["instances"],
        ]
        if kind != "state":
            row += [node["status"], node["changes"], int(node["drift"]), node.get("flags", [])]
        nodes.append(row)
    edges = []
    for edge in graph["edges"]:
        row = [positions[edge["source"]], positions[edge["target"]]]
        if edge.get("status", "unchanged") != "unchanged":
            row.append(edge["status"])
        edges.append(row)
    return {
        "format": FORMAT,
        "version": 1,
        "kind": kind,
        "modules": list(modules),
        "types": list(types),
        "nodes": nodes,
        "edges": edges,
    }


def is_compact(data) -> bool:
    return isinstance(data, dict) and data.get("format") == FORMAT


def decode(data: dict) -> tuple[dict, str]:
    if data.get("version") != 1:
        raise StateError("This graph file was made by a different version of the tool.")
    try:
        kind = data["kind"]
        nodes = []
        for module_at, mode, type_at, name, instances, *change in data["nodes"]:
            module, resource_type = data["modules"][module_at], data["types"][type_at]
            node = {
                "id": address_of(module, mode, resource_type, name),
                "type": resource_type,
                "module": module,
                "mode": mode,
                "instances": instances,
            }
            if kind != "state":
                node["status"], node["changes"], *rest = change
                node["drift"] = bool(rest and rest[0])
                node["flags"] = rest[1] if len(rest) > 1 else []
            nodes.append(node)
        edges = []
        for source, target, *status in data["edges"]:
            edge = {"source": nodes[source]["id"], "target": nodes[target]["id"]}
            if kind != "state":
                edge["status"] = status[0] if status else "unchanged"
            edges.append(edge)
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise StateError(f"Malformed graph file: {error!r}") from error
    return {"nodes": nodes, "edges": edges}, kind
