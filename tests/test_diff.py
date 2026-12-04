import json

import pytest
from diff import diff_states, parse_plan
from make_examples import examples
from parser_core import StateError


def test_example_drift():
    before, after = examples().values()
    result = diff_states(before, after)
    by_status: dict = {}
    for node in result["nodes"]:
        by_status.setdefault(node["status"], {})[node["id"]] = node["changes"]
    assert len(by_status["added"]) == 3
    assert len(by_status["removed"]) == 3
    assert by_status["changed"]["module.security.aws_security_group.database"] == ["ingress"]
    assert by_status["changed"]["module.orders.aws_iam_role_policy.access"] == ["(dependencies)"]
    assert len(by_status["changed"]) == 6
    assert "example-only" not in json.dumps(result)


def test_identical_states_have_no_changes():
    before = next(iter(examples().values()))
    result = diff_states(before, before)
    assert {n["status"] for n in result["nodes"]} == {"unchanged"}


def change(address, actions, before=None, after=None):
    return {
        "mode": "managed",
        "type": "x",
        "name": address,
        "change": {"actions": actions, "before": before, "after": after},
    }


def test_plan_actions_and_drift():
    plan = {
        "format_version": "1.2",
        "planned_values": {},
        "resource_changes": [
            change("new", ["create"], after={"v": 1}),
            change("swap", ["delete", "create"], {"v": "old-secret"}, {"v": "new-secret"}),
            change("same", ["no-op"], {"v": 1}, {"v": 1}),
        ],
        "resource_drift": [change("same", ["update"], {"v": 0}, {"v": 1})],
        "prior_state": {
            "values": {
                "root_module": {
                    "resources": [
                        {"mode": "managed", "type": "x", "name": "swap", "depends_on": ["x.same"]}
                    ]
                }
            }
        },
    }
    result = parse_plan(json.dumps(plan))
    assert {n["id"]: n["status"] for n in result["nodes"]} == {
        "x.new": "added",
        "x.swap": "replaced",
        "x.same": "drifted",
    }
    assert [(e["source"], e["target"]) for e in result["edges"]] == [("x.same", "x.swap")]
    assert "secret" not in json.dumps(result)


@pytest.mark.parametrize("text", ["{}", '{"format_version": "1.0"}', "nope"])
def test_rejects_non_plans(text):
    with pytest.raises(StateError):
        parse_plan(text)
