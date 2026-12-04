import json
import subprocess
import sys

import pytest
from bridge import load, view
from compact import decode
from diff import diff_states
from make_examples import examples
from parser_core import StateError, parse_state

from tfviz.preprocess import preprocess


@pytest.fixture
def states(tmp_path):
    paths = []
    for name, text in examples().items():
        path = tmp_path / name
        path.write_text(text)
        paths.append(str(path))
    return paths


def read(path):
    return decode(json.loads(path.read_text()))


def by_id(graph):
    return sorted(graph["nodes"], key=lambda n: n["id"])


def test_state_round_trips_to_the_same_graph(states, tmp_path):
    out = tmp_path / "out.json"
    preprocess(states[0], None, str(out))
    graph, kind = read(out)
    expected = parse_state(next(iter(examples().values())))
    assert kind == "state"
    assert by_id(graph) == by_id(expected)
    assert graph["edges"] == expected["edges"]


def test_streamed_diff_matches_the_browser_diff(states, tmp_path):
    out = tmp_path / "out.json"
    preprocess(states[0], states[1], str(out))
    graph, kind = read(out)
    expected = diff_states(*examples().values())
    assert kind == "diff"
    assert by_id(graph) == by_id(expected)
    assert graph["edges"] == expected["edges"]
    assert "example-only" not in out.read_text()


def test_page_opens_the_graph_file(states, tmp_path):
    out = tmp_path / "out.json"
    preprocess(states[0], states[1], str(out))
    assert json.loads(load(out.read_text()))["kind"] == "diff"
    assert json.loads(view("", False))["nodes"]


def test_reads_standard_input_with_a_byte_order_mark(tmp_path):
    out = tmp_path / "out.json"
    text = next(iter(examples().values()))
    done = subprocess.run(
        [sys.executable, "-m", "tfviz", "preprocess", "-", "-o", str(out)],
        input=b"\xef\xbb\xbf" + text.encode(),
        capture_output=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert read(out)[0]["nodes"]


@pytest.mark.parametrize(
    "text", ["nope", "[]", '{"version": 3, "resources": []}', '{"version": 4}', '{"version": 4,']
)
def test_rejects_bad_input_without_writing(tmp_path, text):
    source, out = tmp_path / "in.json", tmp_path / "out.json"
    source.write_text(text)
    with pytest.raises(StateError):
        preprocess(str(source), None, str(out))
    assert not out.exists()


def test_refuses_to_overwrite_an_input(states):
    with pytest.raises(StateError):
        preprocess(states[0], None, states[0])
