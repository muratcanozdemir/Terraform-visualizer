"""Stream a state file into a compact graph file, one resource at a time."""

import json
import os
import sys
from contextlib import nullcontext
from hashlib import blake2b
from pathlib import Path

import ijson
from compact import encode
from diff import diff_graphs, instances_of, parse_plan
from parser_core import StateError, graph_of
from risk import WATCHED


def preprocess(state: str, newer: str | None, output: str) -> str:
    """Write the graph file and return a one-line summary."""
    for source in (state, newer):
        if source and source != "-" and os.path.exists(output) and os.path.samefile(source, output):
            raise StateError("The output would overwrite an input file.")
    if state == newer == "-":
        raise StateError("Only one input can come from standard input.")

    if newer is None and is_plan(state):
        # Plans are read whole: their configuration section is needed all at once
        graph, kind = parse_plan(read_text(state)), "plan"
    elif newer is None:
        graph, kind = read_graph(state), "state"
    else:
        old_values: dict = {}
        new_values: dict = {}
        before = read_graph(state, old_values)
        after = read_graph(newer, new_values)
        graph, kind = diff_graphs(before, after, old_values, new_values), "diff"

    with open(output, "w", encoding="utf-8") as file:
        json.dump(encode(graph, kind), file, separators=(",", ":"))
    return (
        f"{output}: {len(graph['nodes'])} resources, {len(graph['edges'])} dependencies, "
        f"{os.path.getsize(output) / 1e6:.1f} MB"
    )


def read_text(source: str) -> str:
    try:
        data = sys.stdin.buffer.read() if source == "-" else Path(source).read_bytes()
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise StateError(f"{source}: not a UTF-8 text file: {error.reason}") from error


def is_plan(source: str) -> bool:
    """`terraform show -json` output starts with its format version."""
    if source == "-":
        head = sys.stdin.buffer.peek(200)
    else:
        with Path(source).open("rb") as file:
            head = file.read(200)
    head = head.removeprefix(b"\xef\xbb\xbf")
    return head.lstrip(b"{ \r\n\t").startswith(b'"format_version"')


def read_graph(source: str, fingerprints: dict | None = None) -> dict:
    """Build the graph without holding the state in memory.

    With `fingerprints`, fill it with a hash of every attribute, for diffing.
    """
    seen = {"version": None, "resources": False}

    def events(file):
        for prefix, event, value in ijson.parse(file, use_float=True):
            if prefix == "version":
                seen["version"] = value
            elif prefix == "resources" and event == "start_array":
                seen["resources"] = True
            yield prefix, event, value

    def resources(file):
        for resource in ijson.items(events(file), "resources.item"):
            if fingerprints is not None:
                for address, key, attributes in instances_of(resource):
                    fingerprints.setdefault(address, {})[key] = {
                        # Values needed to judge risk are kept; the rest are only compared
                        sys.intern(name): value if name in WATCHED else _fingerprint(value)
                        for name, value in attributes.items()
                    }
            yield resource

    # stdin is borrowed, so it must not be closed here
    opened = nullcontext(sys.stdin.buffer) if source == "-" else Path(source).open("rb")  # noqa: SIM115
    try:
        with opened as file:
            if file.peek(3).startswith(b"\xef\xbb\xbf"):
                file.read(3)
            graph = graph_of({"version": 4, "resources": resources(file)})
    except (ijson.JSONError, UnicodeDecodeError) as error:
        raise StateError(f"{source}: not valid JSON: {error}") from error
    except (KeyError, TypeError, AttributeError) as error:
        raise StateError(f"{source}: malformed state file: {error!r}") from error
    if seen["version"] != 4 or not seen["resources"]:
        raise StateError(f"{source}: expected a Terraform state file with format version 4.")
    return graph


def _fingerprint(value) -> bytes:
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return blake2b(canonical.encode(), digest_size=16).digest()
