import json
import time

from bridge import load, load_files, search, trace, view
from diff import diff_states
from views import LIMIT, Index


def state(count, module="module.a.module.b", types=1):
    resources = [
        {
            "module": module,
            "mode": "managed",
            "type": f"t{i % types}",
            "name": f"r{i}",
            "instances": [{"dependencies": [f"{module}.t{(i - 1) % types}.r{i - 1}"] if i else []}],
        }
        for i in range(count)
    ]
    return json.dumps({"version": 4, "resources": resources})


def test_diff_time_grows_linearly():
    # A quadratic diff takes minutes at this size; a linear one about a second
    text = state(30_000)
    started = time.perf_counter()
    result = diff_states(text, text)
    assert time.perf_counter() - started < 15
    assert len(result["nodes"]) == 30_000


def test_large_modules_are_grouped_by_type_then_capped():
    load(state(2_000, types=4))
    grouped = json.loads(view("module.a.module.b", False))
    assert {(n["kind"], n["size"]) for n in grouped["nodes"]} == {("group", 500)}
    assert grouped["hidden"] == 0

    one_type = json.loads(view("module.a.module.b", False, "t1"))
    inside = [n for n in one_type["nodes"] if not n["external"]]
    # 500 of the chosen type, plus the two neighbouring types folded as context
    assert len(one_type["nodes"]) == LIMIT
    assert {n["kind"] for n in inside} == {"resource"}
    assert one_type["hidden"] == 502 - LIMIT


def test_search_then_focus_reaches_a_hidden_resource():
    load(state(2_000))
    address = "module.a.module.b.t0.r1500"
    assert address in json.loads(search("r1500"))
    focused = json.loads(view("", False, "", address))
    assert focused["path"] == "module.a.module.b"
    assert {n["id"].rsplit(".", 1)[1] for n in focused["nodes"]} == {"r1499", "r1500", "r1501"}
    assert len(focused["edges"]) == 2
    assert json.loads(trace(address))["ancestors"] == 1500


def test_each_edge_is_counted_once():
    nodes = [{"id": f"x.{k}", "module": ""} for k in "ab"]
    graph = {"nodes": nodes, "edges": [{"source": "x.a", "target": "x.b"}]}
    assert [e["weight"] for e in Index(graph).view()["edges"]] == [1]


def test_load_files_reads_then_deletes(tmp_path):
    path = tmp_path / "input0"
    path.write_text(state(3), encoding="utf-8-sig")
    assert json.loads(load_files(str(path)))["resources"] == 3
    assert not path.exists()
