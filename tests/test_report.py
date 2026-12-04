import json
import subprocess
import sys

from bridge import load, report, report_markdown, trace, view
from compact import decode
from configuration import configured_edges
from make_examples import examples
from report import changes, markdown, risk

from tfviz.preprocess import preprocess


def node(kind, status, drift=False, name="a", attributes=()):
    return {
        "id": f"{kind}.{name}",
        "type": kind,
        "status": status,
        "drift": drift,
        "changes": list(attributes),
    }


def test_risk_flags():
    assert risk(node("aws_rds_cluster", "replaced")) == "data loss"
    assert risk(node("aws_rds_cluster", "changed")) == ""
    assert risk(node("aws_security_group", "changed")) == "access"
    assert risk(node("aws_iam_role", "unchanged")) == ""


def test_changes_are_filtered_and_sorted_by_risk():
    nodes = [
        node("aws_instance", "added"),
        node("aws_iam_role", "changed", attributes=["policy"]),
        node("aws_s3_bucket", "removed"),
        node("aws_vpc", "unchanged"),
    ]
    assert [r["type"] for r in changes(nodes)] == ["aws_s3_bucket", "aws_iam_role", "aws_instance"]
    assert [r["type"] for r in changes(nodes, text="policy")] == ["aws_iam_role"]
    assert [r["type"] for r in changes(nodes, status="added")] == ["aws_instance"]


def test_markdown_keeps_names_inside_their_cell():
    text = markdown(changes([node("t", "added", name="a|b`@someone\nc")]))
    row = text.strip().splitlines()[-1]
    assert row.startswith("| `t.a\\|b @someone c` |")


def test_bridge_report_and_blast_radius():
    load(*examples().values())
    assert json.loads(report("", "", "risk", False))["total"] == 12
    assert report_markdown("", "removed", "id", False).count("| removed |") == 3
    view("", False)
    blast = json.loads(trace("module.network.aws_vpc.main"))["blast"]
    assert blast["total"] > 20 and blast["modules"][0]["count"] >= blast["modules"][-1]["count"]


def test_configuration_follows_module_inputs_and_outputs():
    def uses(*references):
        return {"x": {"references": list(references)}}

    root = {
        "resources": [
            {"address": "t.net"},
            {"address": "t.lb", "expressions": uses("module.app.id", "module.app")},
        ],
        "module_calls": {
            "app": {
                "expressions": {"up": {"references": ["t.net.id", "t.net"]}},
                "module": {
                    "resources": [{"address": "t.svc", "expressions": uses("var.up")}],
                    "outputs": {"id": {"expression": {"references": ["t.svc[0].id"]}}},
                },
            }
        },
    }
    assert configured_edges(root) == {("t.net", "module.app.t.svc"), ("module.app.t.svc", "t.lb")}


PLAN = {
    "format_version": "1.2",
    "planned_values": {},
    "resource_changes": [
        {
            "mode": "managed",
            "type": "aws_security_group",
            "name": "web",
            "change": {"actions": ["update"], "before": {"a": 1}, "after": {"a": 2}},
        }
    ],
}


def run(tmp_path, plan, *args):
    path = tmp_path / "plan.json"
    path.write_text(plan if isinstance(plan, str) else json.dumps(plan))
    command = [sys.executable, "-m", "tfviz", "drift", str(path), *args]
    return subprocess.run(command, capture_output=True, text=True, check=False)


def test_drift_command_exit_status(tmp_path):
    assert run(tmp_path, PLAN).returncode == 0
    assert run(tmp_path, PLAN, "--fail-on", "changes").returncode == 2
    assert run(tmp_path, PLAN, "--fail-on", "risk").returncode == 2
    drifted = {**PLAN, "resource_drift": PLAN["resource_changes"]}
    done = run(tmp_path, drifted)
    assert done.returncode == 2 and "changed outside Terraform" in done.stdout
    assert run(tmp_path, "nope").returncode == 1


def test_preprocess_accepts_a_plan(tmp_path):
    source, out = tmp_path / "plan.json", tmp_path / "out.json"
    source.write_text(json.dumps({**PLAN, "resource_drift": PLAN["resource_changes"]}))
    preprocess(str(source), None, str(out))
    graph, kind = decode(json.loads(out.read_text()))
    assert kind == "plan" and graph["nodes"][0]["drift"] is True
