"""Collapse a resource graph to one module level, and lay it out in layers."""

STATUSES = ("added", "changed", "replaced", "removed", "drifted")


# More nodes than this cannot be read, and the browser struggles to draw them
LIMIT = 300


class Index:
    """Lookups built once per loaded graph, so a view only visits what it shows."""

    def __init__(self, graph: dict):
        self.nodes = {node["id"]: node for node in graph["nodes"]}
        self.outgoing: dict[str, list[tuple[str, str]]] = {}
        self.incoming: dict[str, list[tuple[str, str]]] = {}
        for edge in graph["edges"]:
            source, target = edge["source"], edge["target"]
            status = edge.get("status", "unchanged")
            self.outgoing.setdefault(source, []).append((target, status))
            self.incoming.setdefault(target, []).append((source, status))

        self.direct: dict[str, list[str]] = {}  # module -> its own resources
        self.subtree: dict[str, list[str]] = {"": list(self.nodes)}
        self.counts: dict[str, dict[str, int]] = {}  # module -> status -> resources
        changed = []
        for address, node in self.nodes.items():
            module, status = node["module"], node.get("status")
            self.direct.setdefault(module, []).append(address)
            if status in STATUSES:
                changed.append(address)
            segments = _segments(module)
            for depth in range(1, len(segments) + 1):
                prefix = ".".join(segments[:depth])
                self.subtree.setdefault(prefix, []).append(address)
                if status in STATUSES:
                    counts = self.counts.setdefault(prefix, {})
                    counts[status] = counts.get(status, 0) + 1
        self.near_changes = set(changed)
        for address in changed:
            self.near_changes.update(self.neighbours(address))

    def neighbours(self, address: str):
        for adjacent in (self.outgoing, self.incoming):
            for other, _ in adjacent.get(address, ()):
                yield other

    def lineage(self, address: str) -> dict:
        return {
            "ancestors": _reachable(self.incoming, address),
            "descendants": _reachable(self.outgoing, address),
        }

    def blast_radius(self, address: str, limit: int = 15) -> dict:
        """Everything that depends on a resource, directly or not, counted by module."""
        modules: dict[str, int] = {}
        found = _reachable(self.outgoing, address)
        for other in found:
            module = self.nodes[other]["module"]
            modules[module] = modules.get(module, 0) + 1
        ranked = sorted(modules.items(), key=lambda item: (-item[1], item[0]))
        return {
            "total": len(found),
            "direct": len({other for other, _ in self.outgoing.get(address, ())}),
            "modules": [{"module": m, "count": c} for m, c in ranked[:limit]],
            "other_modules": max(0, len(ranked) - limit),
        }

    def search(self, text: str, limit: int = 20) -> list[str]:
        needle = text.strip().lower()
        if not needle:
            return []
        found = (address for address in self.nodes if needle in address.lower())
        return sorted(found, key=lambda a: (len(a), a))[:limit]

    def view(
        self,
        path: str = "",
        only_changes: bool = False,
        kind_of: str = "",
        focus: str = "",
        limit: int = LIMIT,
    ) -> dict:
        """Show the module at `path`: its resources, its child modules as single nodes,
        and whatever outside it connects to them.

        `kind_of` narrows to the module's own resources of one type, and `focus`
        shows one resource with its direct neighbours instead.
        Returns "representative", mapping each resource to the node that stands for it.
        """
        if focus in self.nodes:
            chosen = {focus, *self.neighbours(focus)}
            path = self.nodes[focus]["module"]
        elif kind_of:
            chosen = {a for a in self.direct.get(path, ()) if self.nodes[a]["type"] == kind_of}
        else:
            focus = ""
            chosen = set(self.subtree.get(path, ()))
        if only_changes and not focus:
            chosen &= self.near_changes

        scope = chosen
        if not focus:
            scope = chosen | {other for a in chosen for other in self.neighbours(a)}
            if only_changes:
                scope &= self.near_changes

        representative: dict[str, str] = {}
        shown: dict[str, dict] = {}
        for address in sorted(scope):
            node = self.nodes[address]
            if focus:
                key, kind, external = address, "resource", False
            else:
                key, kind, external = _represent(node, path)
            representative[address] = key
            if key not in shown:
                label = key if external or focus else key.removeprefix(f"{path}." if path else "")
                shown[key] = _entry(key, kind, external, label, node)

        # Looking at one type: everything else is context, folded by type
        if kind_of and not focus:
            _group(self.nodes, representative, shown, lambda a: a not in chosen, external=True)

        # Too many to read: first fold resources of the same type together
        if not focus and not kind_of and len(shown) > limit:
            _group(self.nodes, representative, shown, lambda a: True)

        for address, key in representative.items():
            entry = shown[key]
            if entry["kind"] == "module":
                continue
            entry["size"] += 1
            status = self.nodes[address].get("status")
            if status in STATUSES:
                entry["counts"][status] = entry["counts"].get(status, 0) + 1
        for key, entry in shown.items():
            if entry["kind"] != "module":
                continue
            if only_changes:
                members = [a for a in self.subtree[key] if a in self.near_changes]
                for status in (self.nodes[a].get("status") for a in members):
                    if status in STATUSES:
                        entry["counts"][status] = entry["counts"].get(status, 0) + 1
            else:
                members = self.subtree[key]
                entry["counts"] = dict(self.counts.get(key, {}))
            entry["size"] = len(members)

        # Every drawn edge touches a chosen resource, so only those need visiting
        weights: dict[tuple[str, str], list] = {}
        for address in chosen:
            for adjacent, forwards in ((self.outgoing, True), (self.incoming, False)):
                for other, status in adjacent.get(address, ()):
                    # An edge between two chosen resources is counted from its source only
                    if other not in representative or (not forwards and other in chosen):
                        continue
                    pair = (address, other) if forwards else (other, address)
                    source, target = representative[pair[0]], representative[pair[1]]
                    if source == target:
                        continue
                    if shown[source]["external"] and shown[target]["external"]:
                        continue
                    weights.setdefault((source, target), []).append(status)

        connected = {key for pair in weights for key in pair}
        visible = {k: n for k, n in shown.items() if not n["external"] or k in connected}

        # Still too many: keep what was asked for, then changes, then the best connected
        hidden = max(0, len(visible) - limit)
        if hidden:
            degree: dict[str, int] = {}
            for pair in weights:
                for key in pair:
                    degree[key] = degree.get(key, 0) + 1
            ranked = sorted(
                visible,
                key=lambda k: (
                    k != focus,
                    visible[k]["external"],
                    not visible[k]["counts"],
                    -degree.get(k, 0),
                    k,
                ),
            )
            visible = {key: visible[key] for key in ranked[:limit]}

        edges = [
            {
                "source": source,
                "target": target,
                "weight": len(found),
                "status": found[0] if len(set(found)) == 1 else "changed",
            }
            for (source, target), found in sorted(weights.items())
            if source in visible and target in visible
        ]
        return {
            "path": path,
            "nodes": [visible[key] for key in sorted(visible)],
            "edges": edges,
            "hidden": hidden,
            "representative": representative,
        }


def module_view(graph: dict, path: str = "", only_changes: bool = False) -> dict:
    return Index(graph).view(path, only_changes)


def _group(nodes, representative, shown, wanted, external=None) -> None:
    """Replace the wanted resource nodes with one node per module and type."""
    for address, key in representative.items():
        if shown[key]["kind"] != "resource" or not wanted(address):
            continue
        node = nodes[address]
        outside = shown[key]["external"] if external is None else external
        group = f"{node['module']}|{node['type']}" + ("|outside" if outside else "")
        representative[address] = group
        if group not in shown:
            shown[group] = _entry(group, "group", outside, node["type"], node)
    for key in shown.keys() - set(representative.values()):
        del shown[key]


def _entry(key: str, kind: str, external: bool, label: str, node: dict) -> dict:
    entry = {
        "id": key,
        "kind": kind,
        "external": external,
        "label": label,
        "size": 0,
        "counts": {},
    }
    if kind == "resource":
        for field in ("type", "mode", "instances", "status", "changes", "drift"):
            if field in node:
                entry[field] = node[field]
    elif kind == "group":
        entry.update(type=node["type"], module=node["module"], mode=node["mode"])
    return entry


def _reachable(adjacent: dict, start: str) -> list[str]:
    seen: set[str] = set()
    stack = [start]
    while stack:
        for neighbour, _ in adjacent.get(stack.pop(), ()):
            if neighbour not in seen:
                seen.add(neighbour)
                stack.append(neighbour)
    seen.discard(start)
    return sorted(seen)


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
    if len(view["edges"]) > 1500:
        for edge in view["edges"]:
            edge["implied"] = False
        return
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
