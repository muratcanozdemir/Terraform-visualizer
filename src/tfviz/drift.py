"""Check a plan for drift, for use in CI."""

from diff import parse_plan
from report import changes, markdown

from tfviz.preprocess import read_text


def check(plan: str, fail_on: str) -> tuple[str, bool]:
    """Return the Markdown report and whether the check failed."""
    rows = changes(parse_plan(read_text(plan))["nodes"])
    failed = {
        "drift": any(row["drift"] for row in rows),
        "changes": bool(rows),
        "risk": any(row["risk"] for row in rows),
        "never": False,
    }[fail_on]
    report = markdown(rows, limit=200, title="Terraform plan")
    if drifted := sum(row["drift"] for row in rows):
        report += f"\n{drifted} resource(s) changed outside Terraform.\n"
    return report, failed
