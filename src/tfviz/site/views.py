"""Collapse a resource graph to one module level, and lay it out in layers."""

STATUSES = ("added", "changed", "replaced", "removed", "drifted")


def module_view(graph: dict, path: str = "", only_changes: bool = False) -> dict:
    """Show the module at `path`: its resources, its child modules as single nodes,
    and whatever outside it connects to them.
    """
    nodes_by_id = {node["id"]: node for node in graph["nodes"]}
    if only_changes:
        nodes_by_id = _changes_and_neighbours(nodes_by_id, graph["edges"])

    shown: dict[str, dict] = {}
    representative: dict[str, str] = {}
    for address, node in nodes_by_id.items():
        key, kind, external = _represent(node, path)
        representative[address] = key
        entry = shown.get(key)
        if entry is None:
            entry = shown[key] = {
                "id": key,
                "kind": kind,
                "external": external,
                "label": key if external else key.removeprefix(f"{path}." if path else ""),
                "members": [],
                "counts": {},
            }
            if kind == "resource":
                for field in ("type", "mode", "instances", "status", "changes", "drift"):
                    if field in node:
                        entry[field] = node[field]
        entry["members"].append(address)
        status = node.get("status")
        if status in STATUSES:
            entry["counts"][status] = entry["counts"].get(status, 0) + 1

    weights: dict[tuple[str, str], list] = {}
    for edge in graph["edges"]:
        source = representative.get(edge["source"])
        target = representative.get(edge["target"])
        if source is None or target is None or source == target:
            continue
        if shown[source]["external"] and shown[target]["external"]:
            continue
        weights.setdefault((source, target), []).append(edge.get("status", "unchanged"))

    connected = {key for pair in weights for key in pair}
    visible = [n for key, n in shown.items() if not n["external"] or key in connected]
    edges = [
        {
            "source": source,
            "target": target,
            "weight": len(found),
            "status": found[0] if len(set(found)) == 1 else "changed",
        }
        for (source, target), found in sorted(weights.items())
    ]
    return {"path": path, "nodes": sorted(visible, key=lambda n: n["id"]), "edges": edges}


def layers(view: dict) -> list[list[str]]:
    """Order nodes into columns so dependencies sit left of their dependents.

    Collapsing modules can create cycles; the edge closing a cycle is ignored.
    """
    order, forward = _acyclic(view)

    depth = {key: 0 for key in forward}
    parents: dict[str, list[str]] = {key: [] for key in forward}
    for source in reversed(order):
        for target in forward[source]:
            depth[target] = max(depth[target], depth[source] + 1)
            parents[target].append(source)

    columns: list[list[str]] = [[] for _ in range(max(depth.values(), default=-1) + 1)]
    for key in sorted(depth):
        columns[depth[key]].append(key)
    # Put each node near the average row of its parents, which reduces edge crossings
    row: dict[str, float] = {}
    for column in columns:
        column.sort(
            key=lambda k: (
                sum(row[p] for p in parents[k]) / len(parents[k]) if parents[k] else 0,
                k,
            )
        )
        row.update({key: index for index, key in enumerate(column)})
    return columns


def mark_implied(view: dict) -> None:
    """Flag edges whose ordering a longer path already shows (transitive reduction).

    Added and removed edges are never flagged, so a diff cannot hide them.
    """
    order, forward = _acyclic(view)
    reachable: dict[str, set[str]] = {}
    for key in order:  # dependents come before their dependencies
        reachable[key] = set(forward[key]).union(*(reachable[t] for t in forward[key]))
    for edge in view["edges"]:
        source, target = edge["source"], edge["target"]
        edge["implied"] = (
            edge["status"] not in ("added", "removed")
            and target in forward[source]
            and any(target in reachable[other] for other in forward[source] if other != target)
        )


def _acyclic(view: dict) -> tuple[list[str], dict[str, list[str]]]:
    """Depth-first order (post-order) and the edges left after dropping cycle closers."""
    outgoing: dict[str, list[str]] = {node["id"]: [] for node in view["nodes"]}
    for edge in view["edges"]:
        outgoing[edge["source"]].append(edge["target"])

    order: list[str] = []
    state: dict[str, int] = {}  # 1 = on the current path, 2 = finished
    forward: dict[str, list[str]] = {key: [] for key in outgoing}
    for root, neighbours in outgoing.items():
        if root in state:
            continue
        state[root] = 1
        stack = [(root, iter(neighbours))]
        while stack:
            current, pending = stack[-1]
            target = next(pending, None)
            if target is None:
                state[current] = 2
                order.append(current)
                stack.pop()
            elif state.get(target) != 1:
                forward[current].append(target)
                if target not in state:
                    state[target] = 1
                    stack.append((target, iter(outgoing[target])))
    return order, forward


def _represent(node: dict, path: str) -> tuple[str, str, bool]:
    """Which node stands for this resource when looking at module `path`."""
    module = node["module"]
    if module == path:
        return node["id"], "resource", False
    here = _segments(path)
    there = _segments(module)
    if there[: len(here)] == here:
        return ".".join(there[: len(here) + 1]), "module", False
    common = 0
    while common < min(len(here), len(there)) and here[common] == there[common]:
        common += 1
    if common == len(there):  # lives in an enclosing module
        return node["id"], "resource", True
    return ".".join(there[: common + 1]), "module", True


def _segments(module: str) -> list[str]:
    """Split "module.a.module.b" into ["module.a", "module.b"]."""
    parts = module.split(".") if module else []
    return [".".join(parts[i : i + 2]) for i in range(0, len(parts), 2)]


def _changes_and_neighbours(nodes: dict, edges: list[dict]) -> dict:
    changed = {key for key, node in nodes.items() if node.get("status") in STATUSES}
    keep = set(changed)
    for edge in edges:
        if edge["source"] in changed or edge["target"] in changed:
            keep |= {edge["source"], edge["target"]}
    return {key: node for key, node in nodes.items() if key in keep}
