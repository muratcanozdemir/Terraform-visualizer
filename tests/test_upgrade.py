"""Scenario: the same infrastructure before and after an AWS provider 3.x to 5.x upgrade."""

import json

import pytest
from compact import decode
from diff import diff_states
from make_examples import upgrade_examples
from report import changes

from tfviz.preprocess import preprocess


@pytest.fixture(scope="module")
def nodes():
    return {n["id"]: n for n in diff_states(*upgrade_examples().values())["nodes"]}


def test_renamed_arguments_show_as_dropped_and_new(nodes):
    assert nodes["module.data.aws_db_instance.main"]["changes"] == [
        "(schema version)",
        "+db_name",
        "-name",
    ]
    cache = nodes["module.data.aws_elasticache_replication_group.main"]["changes"]
    assert {"-number_cache_clusters", "+num_cache_clusters"} <= set(cache)
    assert nodes["module.network.aws_eip.nat"]["changes"] == ["+domain"]


def test_a_renamed_resource_type_is_linked(nodes):
    old = nodes["module.storage.aws_s3_bucket_object.index"]
    new = nodes["module.storage.aws_s3_object.index"]
    assert (old["status"], new["status"]) == ("removed", "added")
    assert old["changes"] == [f"(moved to {new['id']})"]
    assert new["changes"] == [f"(moved from {old['id']})"]


def test_split_out_resources_are_new_not_moves(nodes):
    split = nodes["module.storage.aws_s3_bucket_versioning.assets"]
    assert split["status"] == "added" and split["changes"] == []
    assert nodes["module.storage.aws_s3_bucket.assets"]["status"] == "unchanged"


def test_untouched_resources_stay_quiet(nodes):
    assert nodes["module.network.aws_vpc.main"]["status"] == "unchanged"
    assert len(changes(nodes.values())) == 10


def test_preprocess_reaches_the_same_result(nodes, tmp_path):
    paths = []
    for name, text in upgrade_examples().items():
        (tmp_path / name).write_text(text)
        paths.append(str(tmp_path / name))
    out = tmp_path / "out.json"
    preprocess(*paths, str(out))
    graph, _ = decode(json.loads(out.read_text()))
    assert {n["id"]: n["changes"] for n in graph["nodes"]} == {
        key: node["changes"] for key, node in nodes.items()
    }
