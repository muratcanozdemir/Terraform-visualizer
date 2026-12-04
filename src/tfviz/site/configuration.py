"""Dependencies as written in the configuration section of a plan.

Follows references through module inputs and outputs. `local` values are not part of
the plan JSON, so dependencies that run through them cannot be seen.
"""


def configured_edges(root: dict) -> set[tuple[str, str]]:
    """Return (dependency, dependent) pairs of resource addresses without instance keys."""
    modules: dict[str, tuple[dict, dict]] = {}  # path -> (module, the call that made it)
    pending = [("", root, {})]
    while pending:
        path, module, call = pending.pop()
        modules[path] = (module, call)
        for name, child in module.get("module_calls", {}).items():
            pending.append((_join(path, f"module.{name}"), child.get("module", {}), child))

    cache: dict[tuple[str, str], set[str]] = {}

    def resolve(path: str, reference: str) -> set[str]:
        """The resources a reference written inside module `path` leads to."""
        key = (path, reference)
        if key in cache:
            return cache[key]
        cache[key] = set()  # stops cycles
        found: set[str] = set()
        parts = _strip_keys(reference).split(".")
        if parts[0] == "var" and path and len(parts) > 1:
            parent = path.rpartition(".module.")[0] if ".module." in path else ""
            expression = modules[path][1].get("expressions", {}).get(parts[1], {})
            for inner in _references(expression):
                found |= resolve(parent, inner)
        elif parts[0] == "module" and len(parts) > 1:
            child = _join(path, f"module.{parts[1]}")
            if child in modules:
                outputs = modules[child][0].get("outputs", {})
                wanted = [parts[2]] if len(parts) > 2 else list(outputs)
                for name in wanted:
                    output = outputs.get(name, {})
                    for inner in [
                        *_references(output.get("expression")),
                        *output.get("depends_on", []),
                    ]:
                        found |= resolve(child, inner)
        elif parts[0] not in ("var", "local", "each", "count", "self", "path", "terraform"):
            size = 3 if parts[0] == "data" else 2
            if len(parts) >= size:
                found.add(_join(path, ".".join(parts[:size])))
        cache[key] = found
        return found

    edges: set[tuple[str, str]] = set()
    for path, (module, call) in modules.items():
        parent = path.rpartition(".module.")[0] if ".module." in path else ""
        # depends_on, count and for_each on a module call apply to everything in it
        inherited: set[str] = set()
        if path:
            for reference in [
                *call.get("depends_on", []),
                *_references(call.get("count_expression")),
                *_references(call.get("for_each_expression")),
            ]:
                inherited |= resolve(parent, reference)
        for resource in module.get("resources", []):
            target = _join(path, resource["address"])
            sources = set(inherited)
            written = [
                *_references(resource.get("expressions")),
                *_references(resource.get("count_expression")),
                *_references(resource.get("for_each_expression")),
                *resource.get("depends_on", []),
            ]
            for reference in written:
                sources |= resolve(path, reference)
            edges |= {(source, target) for source in sources if source != target}
    return edges


def _references(expression):
    """Expressions nest blocks as dicts and lists, each leaf holding "references"."""
    if isinstance(expression, dict):
        yield from expression.get("references", [])
        for key, value in expression.items():
            if key not in ("references", "constant_value"):
                yield from _references(value)
    elif isinstance(expression, list):
        for item in expression:
            yield from _references(item)


def _strip_keys(reference: str) -> str:
    result, depth = [], 0
    for char in reference:
        depth += char == "["
        if not depth:
            result.append(char)
        depth -= char == "]"
    return "".join(result)


def _join(path: str, rest: str) -> str:
    return f"{path}.{rest}" if path else rest
