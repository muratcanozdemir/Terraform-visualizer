import json

import pytest
from compact import decode
from diff import diff_states, parse_plan
from make_examples import examples, upgrade_examples
from report import changes
from risk import risks, value_flags

from tfviz.preprocess import preprocess


def flags_by_id(graph):
    return {row["id"]: row["risk"] for row in changes(graph["nodes"])}


def policy(action, effect="Allow"):
    return json.dumps({"Statement": [{"Effect": effect, "Action": action}]})


@pytest.mark.parametrize(
    "before,after,expected",
    [
        ({"storage_encrypted": True}, {"storage_encrypted": False}, "encryption off"),
        ({"deletion_protection": True}, {"deletion_protection": False}, "protection off"),
        ({"skip_final_snapshot": False}, {"skip_final_snapshot": True}, "protection off"),
        ({"backup_retention_period": 14}, {"backup_retention_period": 1}, "retention reduced"),
        ({"retention_in_days": 0}, {"retention_in_days": 30}, "retention reduced"),
        ({}, {"publicly_accessible": True}, "exposed to internet"),
        ({"ingress": []}, {"ingress": [{"cidr_blocks": ["0.0.0.0/0"]}]}, "exposed to internet"),
        ({"block_public_acls": True}, {"block_public_acls": False}, "public access unblocked"),
        ({"policy": policy("s3:Get")}, {"policy": policy("*")}, "wildcard permissions"),
    ],
)
def test_value_rules(before, after, expected):
    assert value_flags("aws_x", before, after) == {expected}
    assert value_flags("aws_x", after, after) <= {expected}


def test_safe_changes_are_not_flagged():
    assert not value_flags("aws_x", {"retention_in_days": 30}, {"retention_in_days": 0})
    assert not value_flags(
        "aws_security_group_rule", {}, {"type": "egress", "cidr_blocks": ["::/0"]}
    )
    assert not value_flags("aws_x", {}, {"policy": policy("*", "Deny")})
    assert not value_flags("aws_x", {}, {"policy": "not json"})


def test_example_drift_flags_the_reduced_backups():
    found = flags_by_id(diff_states(*examples().values()))
    assert found["module.data.module.postgres.aws_rds_cluster.main"] == "retention reduced"


def test_upgrade_flags():
    found = flags_by_id(diff_states(*upgrade_examples().values()))
    assert found["module.data.aws_db_instance.main"] == "argument removed, schema change"
    assert found["module.storage.aws_s3_bucket_object.index"] == "moved: check import"


def state(*instances, kind="aws_db_instance"):
    resource = {"mode": "managed", "type": kind, "name": "db", "instances": list(instances)}
    return json.dumps({"version": 4, "resources": [resource]})


def test_a_new_id_is_a_replacement_that_loses_data():
    before = state({"attributes": {"id": "a"}})
    node = diff_states(before, state({"attributes": {"id": "b"}}))["nodes"][0]
    assert node["status"] == "replaced" and risks(node) == ["data loss"]


def test_losing_an_instance_of_a_stateful_resource():
    two = state({"index_key": 0, "attributes": {}}, {"index_key": 1, "attributes": {}})
    node = diff_states(two, state({"index_key": 0, "attributes": {}}))["nodes"][0]
    assert risks(node) == ["data loss"]


def test_preprocess_flags_the_same_without_writing_values(tmp_path):
    paths = []
    for name, text in examples().items():
        (tmp_path / name).write_text(text)
        paths.append(str(tmp_path / name))
    out = tmp_path / "out.json"
    preprocess(*paths, str(out))
    assert flags_by_id(decode(json.loads(out.read_text()))[0]) == flags_by_id(
        diff_states(*examples().values())
    )
    assert 'ingress":[' not in out.read_text()


def change(kind, name, actions, before, after):
    return {
        "mode": "managed",
        "type": kind,
        "name": name,
        "change": {"actions": actions, "before": before, "after": after},
    }


def test_plan_for_a_next_version():
    """A plan made with the new provider or engine version, nothing applied yet."""
    plan = {
        "format_version": "1.2",
        "planned_values": {},
        "resource_changes": [
            change("aws_db_instance", "main", ["delete", "create"], {"v": 14}, {"v": 16}),
            change("aws_instance", "web", ["create", "delete"], {"a": 1}, {"a": 2}),
            change("aws_eip", "nat", ["update"], {"vpc": True}, {"domain": "vpc"}),
            change(
                "aws_security_group",
                "web",
                ["update"],
                {"ingress": []},
                {"ingress": [{"cidr_blocks": ["0.0.0.0/0"], "token": "hunter2"}]},
            ),
            change("aws_dynamodb_table", "t", ["delete"], {"a": 1}, None),
        ],
    }
    graph = parse_plan(json.dumps(plan))
    assert flags_by_id(graph) == {
        "aws_db_instance.main": "data loss",
        "aws_dynamodb_table.t": "data loss",
        "aws_security_group.web": "exposed to internet, access",
        "aws_instance.web": "replacement",
        "aws_eip.nat": "argument removed",
    }
    assert "hunter2" not in json.dumps(graph)
