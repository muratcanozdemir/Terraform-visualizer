"""The list of changes behind a diff or plan: risk flags, filtering and Markdown."""

import re

from views import STATUSES

# Resource types whose destruction usually loses data
_STATEFUL = re.compile(
    r"(_db_|_rds_|dynamodb_table|s3_bucket$|ebs_volume|efs_file_system|elasticache|redshift"
    r"|opensearch|elasticsearch|docdb|neptune|kms_key|secretsmanager_secret$|_database"
    r"|_disk$|_storage_(account|bucket)|persistent_volume)"
)
# Resource types that control who can reach or do what
_ACCESS = re.compile(
    r"(security_group|network_acl|firewall|_iam_|^iam_|role_(assignment|binding|policy)"
    r"|_policy$|policy_attachment|public_access_block|waf|kms_)"
)
COLUMNS = ("risk", "status", "id", "type")
_SEVERITY = {"data loss": 0, "access": 1, "": 2}


def risk(node: dict) -> str:
    """A hint for reviewers, judged from the resource type alone."""
    status = node.get("status")
    if status not in STATUSES:
        return ""
    kind = node["type"]
    if status in ("removed", "replaced") and _STATEFUL.search(kind):
        return "data loss"
    return "access" if _ACCESS.search(kind) else ""


def changes(nodes, text: str = "", status: str = "", sort: str = "risk", reverse=False):
    needle = text.strip().lower()
    rows = []
    for node in nodes:
        if node.get("status") not in STATUSES:
            continue
        if status and node["status"] != status and not (status == "drifted" and node.get("drift")):
            continue
        row = {
            "id": node["id"],
            "type": node["type"],
            "status": node["status"],
            "drift": bool(node.get("drift")),
            "changes": node.get("changes", []),
            "risk": risk(node),
        }
        if needle and needle not in " ".join([row["id"], row["risk"], *row["changes"]]).lower():
            continue
        rows.append(row)
    column = sort if sort in COLUMNS else "risk"
    rows.sort(key=lambda r: r["id"])
    rows.sort(
        key=lambda r: _SEVERITY[r["risk"]] if column == "risk" else r[column], reverse=reverse
    )
    return rows


def markdown(rows: list[dict], limit: int = 5000, title: str = "Terraform changes") -> str:
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    summary = ", ".join(f"{counts[s]} {s}" for s in STATUSES if s in counts) or "No changes"
    lines = [f"## {title}", "", f"{summary}.", ""]
    if rows:
        lines += [
            "| Resource | Status | Changed outside Terraform | Risk | Changed attributes |",
            "|---|---|---|---|---|",
        ]
    for row in rows[:limit]:
        cells = [
            _code(row["id"]),
            row["status"],
            "yes" if row["drift"] else "",
            row["risk"],
            ", ".join(_code(name) for name in row["changes"]),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    if len(rows) > limit:
        lines += ["", f"{len(rows) - limit} more not listed."]
    return "\n".join(lines) + "\n"


def _code(text: str) -> str:
    # Names come from the input file: keep them from breaking the table or adding markup
    return "`" + re.sub(r"[`\r\n]", " ", text).replace("|", "\\|") + "`"
