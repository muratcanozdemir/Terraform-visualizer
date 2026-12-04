import json

from bridge import load, view
from make_examples import OUT, examples, upgrade_examples
from parser_core import parse_state
from views import layers, mark_implied, module_view


def node(address, module=""):
    return {"id": address, "module": module}


GRAPH = {
    "nodes": [
        node("x.root"),
        node("module.a.x.one", "module.a"),
        node("module.a.module.b.x.two", "module.a.module.b"),
        node("module.c.x.three", "module.c"),
    ],
    "edges": [
        {"source": "x.root", "target": "module.a.x.one"},
        {"source": "module.a.x.one", "target": "module.a.module.b.x.two"},
        {"source": "module.a.module.b.x.two", "target": "module.c.x.three"},
    ],
}


def shape(result):
    return (
        {n["id"]: (n["kind"], n["external"]) for n in result["nodes"]},
        {(e["source"], e["target"]) for e in result["edges"]},
    )


def test_root_collapses_each_top_level_module():
    assert shape(module_view(GRAPH)) == (
        {
            "x.root": ("resource", False),
            "module.a": ("module", False),
            "module.c": ("module", False),
        },
        {("x.root", "module.a"), ("module.a", "module.c")},
    )


def test_drilling_down_keeps_outside_neighbours():
    nodes, edges = shape(module_view(GRAPH, "module.a.module.b"))
    assert nodes == {
        "module.a.module.b.x.two": ("resource", False),
        "module.a.x.one": ("resource", True),
        "module.c": ("module", True),
    }
    assert edges == {
        ("module.a.x.one", "module.a.module.b.x.two"),
        ("module.a.module.b.x.two", "module.c"),
    }


def test_layers_put_dependencies_first_and_survive_cycles():
    cyclic = {
        "nodes": [{"id": k} for k in "abc"],
        "edges": [
            {"source": "a", "target": "b"},
            {"source": "b", "target": "c"},
            {"source": "c", "target": "a"},
        ],
    }
    assert layers(cyclic) == [["a"], ["b"], ["c"]]
    assert layers({"nodes": [], "edges": []}) == []


def test_committed_examples_are_current():
    for name, text in {**examples(), **upgrade_examples()}.items():
        assert (OUT / name).read_text() == text


def test_examples_only_depend_on_resources_that_exist():
    for text in examples().values():
        known = {n["id"] for n in parse_state(text)["nodes"]}
        for resource in json.loads(text)["resources"]:
            for instance in resource["instances"]:
                missing = set(instance["dependencies"]) - known
                # The drifted state deletes resources nothing else points to
                assert not missing


def test_bridge_views_every_level_of_the_example_diff():
    before, after = examples().values()
    assert json.loads(load(before, after))["kind"] == "diff"
    pending, seen = [""], 0
    while pending:
        result = json.loads(view(pending.pop(), False))
        seen += 1
        pending += [n["id"] for n in result["nodes"] if n["kind"] == "module" and not n["external"]]
    assert seen > 15


def test_implied_edges_are_flagged_but_diff_edges_are_not():
    pairs = [("a", "b"), ("b", "c"), ("a", "c")]
    view_ = {
        "nodes": [{"id": k} for k in "abc"],
        "edges": [{"source": s, "target": t, "status": "unchanged"} for s, t in pairs],
    }
    mark_implied(view_)
    assert [e["implied"] for e in view_["edges"]] == [False, False, True]
    view_["edges"][2]["status"] = "added"
    mark_implied(view_)
    assert not any(e["implied"] for e in view_["edges"])
