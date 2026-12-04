import json
from pathlib import Path

import pytest
from parser_core import StateError, parse_state
from views import Index

SAMPLE = (Path(__file__).parent / "sample.tfstate").read_text()


@pytest.fixture
def graph():
    return parse_state(SAMPLE)


def edges(graph):
    return {(edge["source"], edge["target"]) for edge in graph["edges"]}


def test_nodes_are_resource_addresses(graph):
    assert {node["id"]: node["instances"] for node in graph["nodes"]} == {
        "data.aws_region.current": 1,
        "module.net.aws_vpc.main": 1,
        "module.net.aws_subnet.a": 2,
        "aws_instance.web": 1,
    }


def test_edges_follow_dependencies_and_skip_unknown_ones(graph):
    assert edges(graph) == {
        ("module.net.aws_vpc.main", "module.net.aws_subnet.a"),
        ("module.net.aws_subnet.a", "aws_instance.web"),
        ("data.aws_region.current", "aws_instance.web"),
    }


def test_attributes_never_reach_the_output(graph):
    assert "hunter2" not in json.dumps(graph)


def test_module_instances_collapse_into_one_node():
    resources = [
        {
            "module": f'module.app["{key}"]',
            "mode": "managed",
            "type": "null_resource",
            "name": "x",
            "instances": [{}],
        }
        for key in ("eu", "us[1].a")
    ]
    result = parse_state(json.dumps({"version": 4, "resources": resources}))
    assert [(n["id"], n["instances"]) for n in result["nodes"]] == [
        ("module.app.null_resource.x", 2)
    ]


def lineage(graph, address):
    return Index(graph).lineage(address)


def test_lineage_is_transitive_both_ways(graph):
    assert lineage(graph, "module.net.aws_subnet.a") == {
        "ancestors": ["module.net.aws_vpc.main"],
        "descendants": ["aws_instance.web"],
    }
    assert lineage(graph, "module.net.aws_vpc.main")["descendants"] == [
        "aws_instance.web",
        "module.net.aws_subnet.a",
    ]


def test_lineage_terminates_on_a_cycle():
    nodes = [{"id": key, "module": ""} for key in "ab"]
    cyclic = {
        "nodes": nodes,
        "edges": [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}],
    }
    assert lineage(cyclic, "a") == {"ancestors": ["b"], "descendants": ["b"]}


def test_empty_state():
    assert parse_state('{"version": 4, "resources": []}') == {"nodes": [], "edges": []}


@pytest.mark.parametrize(
    "text",
    ["nope", "[]", '{"version": 3}', '{"version": 4}', '{"version": 4, "resources": [1]}'],
)
def test_rejects_bad_input(text):
    with pytest.raises(StateError):
        parse_state(text)
