"""Compare two states, or read a plan, into a graph annotated with what changed.

Only attribute names are reported, never values: they often hold secrets.
"""

import json

from parser_core import StateError, address_of, load_json, parse_state, strip_indexes

_ACTIONS = {
    ("no-op",): "unchanged",
    ("read",): "unchanged",
    ("create",): "added",
    ("delete",): "removed",
    ("forget",): "removed",
    ("update",): "changed",
    ("delete", "create"): "replaced",
    ("create", "delete"): "replaced",
}


def diff_states(before_text: str, after_text: str) -> dict:
    before, after = parse_state(before_text), parse_state(after_text)
    old_attributes, new_attributes = _instances(before_text), _instances(after_text)
    old_nodes = {node["id"]: node for node in before["nodes"]}
    new_nodes = {node["id"]: node for node in after["nodes"]}
    old_edges = {(e["source"], e["target"]) for e in before["edges"]}
    new_edges = {(e["source"], e["target"]) for e in after["edges"]}

    nodes = []
    for address in sorted(old_nodes.keys() | new_nodes.keys()):
        changes: list[str] = []
        if address not in old_nodes:
            status = "added"
        elif address not in new_nodes:
            status = "removed"
        else:
            old, new = old_attributes.get(address, {}), new_attributes.get(address, {})
            names = set()
            if old.keys() != new.keys():
                names.add("(instances)")
            for key in old.keys() & new.keys():
                names |= _changed_names(old[key], new[key])
            if {e for e in old_edges if e[1] == address} != {
                e for e in new_edges if e[1] == address
            }:
                names.add("(dependencies)")
            changes = sorted(names)
            status = "changed" if changes else "unchanged"
        node = new_nodes.get(address) or old_nodes[address]
        nodes.append({**node, "status": status, "changes": changes, "drift": False})

    edges = [
        {
            "source": source,
            "target": target,
            "status": "added"
            if (source, target) not in old_edges
            else "removed"
            if (source, target) not in new_edges
            else "unchanged",
        }
        for source, target in sorted(old_edges | new_edges)
    ]
    return {"nodes": nodes, "edges": edges}


def parse_plan(text: str) -> dict:
    """Read the output of `terraform show -json <planfile>`."""
    plan = load_json(text)
    if not isinstance(plan, dict) or "format_version" not in plan or "planned_values" not in plan:
        raise StateError("Expected the output of `terraform show -json <planfile>`.")
    try:
        nodes: dict[str, dict] = {}
        statuses: dict[str, list[str]] = {}
        for entry in plan.get("resource_changes", []):
            node = _plan_node(nodes, entry)
            node["instances"] += 1
            change = entry["change"]
            status = _ACTIONS.get(tuple(change["actions"]), "changed")
            statuses.setdefault(node["id"], []).append(status)
            if status in ("changed", "replaced"):
                _add_changes(node, change)
        for entry in plan.get("resource_drift", []):
            node = _plan_node(nodes, entry)
            node["drift"] = True
            _add_changes(node, entry["change"])
        for address, node in nodes.items():
            found = set(statuses.get(address, ["unchanged"]))
            node["status"] = found.pop() if len(found) == 1 else "changed"
            if node["drift"] and node["status"] == "unchanged":
                node["status"] = "drifted"

        root = plan.get("prior_state", {}).get("values", {}).get("root_module", {})
        edges = sorted(
            {
                (strip_indexes(source), target)
                for target, source in _plan_dependencies(root)
                if strip_indexes(source) in nodes and target in nodes
            }
        )
    except (KeyError, TypeError, AttributeError) as error:
        raise StateError(f"Malformed plan file: {error!r}") from error
    return {
        "nodes": list(nodes.values()),
        "edges": [
            {"source": source, "target": target, "status": "unchanged"}
            for source, target in edges
            if source != target
        ],
    }


def _plan_node(nodes: dict, entry: dict) -> dict:
    module = strip_indexes(entry.get("module_address", ""))
    address = address_of(module, entry["mode"], entry["type"], entry["name"])
    return nodes.setdefault(
        address,
        {
            "id": address,
            "type": entry["type"],
            "module": module,
            "mode": entry["mode"],
            "instances": 0,
            "changes": [],
            "drift": False,
        },
    )


def _plan_dependencies(module: dict):
    for resource in module.get("resources", []):
        target = address_of(
            strip_indexes(module.get("address", "")),
            resource["mode"],
            resource["type"],
            resource["name"],
        )
        for source in resource.get("depends_on", []):
            yield target, source
    for child in module.get("child_modules", []):
        yield from _plan_dependencies(child)


def _add_changes(node: dict, change: dict) -> None:
    before, after = change.get("before"), change.get("after")
    if before is None or after is None:
        return
    # Values only known after apply are missing from "after" and flagged in "after_unknown"
    unknown = {key for key, flag in (change.get("after_unknown") or {}).items() if flag is True}
    names = _changed_names(before, after) | (unknown - before.keys())
    node["changes"] = sorted(set(node["changes"]) | names)


def _changed_names(before: dict, after: dict) -> set[str]:
    missing = object()
    return {
        key
        for key in before.keys() | after.keys()
        if before.get(key, missing) != after.get(key, missing)
    }


def _instances(text: str) -> dict[str, dict[str, dict]]:
    """Map resource address -> instance key -> attributes."""
    result: dict[str, dict[str, dict]] = {}
    for resource in json.loads(text)["resources"]:
        module = resource.get("module", "")
        address = address_of(
            strip_indexes(module), resource["mode"], resource["type"], resource["name"]
        )
        for instance in resource.get("instances", []):
            key = json.dumps([module, instance.get("index_key"), instance.get("deposed")])
            result.setdefault(address, {})[key] = instance.get("attributes") or {}
    return result
