"""Judge how risky a change is.

Values are inspected here, but only labels leave this module: values can be secrets.
"""

import json
import re

# Most serious first. The order is used for sorting and display.
LABELS = (
    "data loss",
    "exposed to internet",
    "public access unblocked",
    "wildcard permissions",
    "encryption off",
    "protection off",
    "retention reduced",
    "replacement",
    "moved: check import",
    "access",
    "argument removed",
    "schema change",
)
CHANGED = ("added", "changed", "replaced", "removed", "drifted")

# Resource types whose destruction usually loses data
_STATEFUL = re.compile(
    r"(_db_(instance|cluster)$|_rds_cluster$|dynamodb_table$|s3_bucket$|ebs_volume|efs_file_system"
    r"|elasticache_(cluster|replication_group)|redshift_cluster|(opensearch|elasticsearch)_domain"
    r"|docdb_cluster$|neptune_cluster$|kms_key$|secretsmanager_secret$|_database(_instance)?$"
    r"|_disk$|_storage_(account|bucket)$|persistent_volume)"
)
# Resource types that control who can reach or do what
_ACCESS = re.compile(
    r"(security_group|network_acl|firewall|_iam_|^iam_|role_(assignment|binding|policy)"
    r"|_policy$|policy_attachment|public_access_block|waf|kms_)"
)

_ENCRYPTION = (
    "encrypted",
    "storage_encrypted",
    "kms_encrypted",
    "at_rest_encryption_enabled",
    "transit_encryption_enabled",
    "enable_key_rotation",
)
_PROTECTION = (
    "deletion_protection",
    "deletion_protection_enabled",
    "enable_deletion_protection",
)
_UNSAFE_WHEN_ON = ("skip_final_snapshot", "force_destroy")
_RETENTION = (
    "backup_retention_period",
    "retention_in_days",
    "snapshot_retention_limit",
    "deletion_window_in_days",
)
_PUBLIC_BLOCKS = (
    "block_public_acls",
    "block_public_policy",
    "ignore_public_acls",
    "restrict_public_buckets",
)
_SOURCES = ("ingress", "cidr_blocks", "ipv6_cidr_blocks", "cidr_ipv4", "cidr_ipv6", "source_ranges")
_POLICIES = ("policy", "assume_role_policy", "inline_policy")

# Attributes whose values are needed to judge a change; everything else may be hashed
WATCHED = frozenset(
    (*_ENCRYPTION, *_PROTECTION, *_UNSAFE_WHEN_ON, *_RETENTION, *_PUBLIC_BLOCKS, *_SOURCES)
    + (*_POLICIES, "publicly_accessible", "acl", "type")
)


def value_flags(kind: str, before: dict, after: dict) -> set[str]:
    """Flags for how one instance's attributes changed. `before` is {} for a new one."""
    found = set()
    for name in _ENCRYPTION:
        if (
            before.get(name) is True
            and after.get(name) is False
            or not before
            and after.get(name) is False
            and name != "enable_key_rotation"
        ):
            found.add("encryption off")
    if any(before.get(n) is True and after.get(n) is False for n in _PROTECTION):
        found.add("protection off")
    if any(after.get(n) is True and before.get(n) is not True for n in _UNSAFE_WHEN_ON):
        found.add("protection off")
    if any(_reduced(name, before.get(name), after.get(name)) for name in _RETENTION):
        found.add("retention reduced")
    if any(before.get(n) is True and after.get(n) is False for n in _PUBLIC_BLOCKS):
        found.add("public access unblocked")
    public_acl = str(after.get("acl", "")).startswith("public-")
    if (
        after.get("publicly_accessible") is True and before.get("publicly_accessible") is not True
    ) or (public_acl and after.get("acl") != before.get("acl")):
        found.add("exposed to internet")
    # Outbound rules open to everywhere are normal; inbound ones are not
    outbound = after.get("type") == "egress" or "egress" in kind
    if not outbound and any(_open(after.get(n)) and not _open(before.get(n)) for n in _SOURCES):
        found.add("exposed to internet")
    if any(_wildcard(after.get(n)) and not _wildcard(before.get(n)) for n in _POLICIES):
        found.add("wildcard permissions")
    return found


def removal_flags(kind: str) -> set[str]:
    """For instances that vanished from a resource that otherwise remains."""
    return {"data loss"} if _STATEFUL.search(kind) else set()


def risks(node: dict) -> list[str]:
    """All flags for a changed resource: from its values, its type and what happened."""
    status = node.get("status")
    if status not in CHANGED:
        return []
    found = set(node.get("flags", ()))
    kind, changes = node["type"], node.get("changes", [])
    moved = any(str(change).startswith("(moved ") for change in changes)
    if status in ("removed", "replaced"):
        if moved:
            found.add("moved: check import")
        elif node.get("mode") != "data" and _STATEFUL.search(kind):
            found.add("data loss")
        if status == "replaced" and "data loss" not in found:
            found.add("replacement")
        if status == "removed" and kind.endswith("public_access_block"):
            found.add("public access unblocked")
    if _ACCESS.search(kind):
        found.add("access")
    if any(str(change).startswith("-") for change in changes):
        found.add("argument removed")
    if "(schema version)" in changes:
        found.add("schema change")
    return [label for label in LABELS if label in found]


def _reduced(name: str, before, after) -> bool:
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in (before, after)):
        return False
    if name == "retention_in_days":  # 0 keeps logs forever
        before, after = before or float("inf"), after or float("inf")
    return after < before


def _open(value) -> bool:
    if isinstance(value, str):
        return value in ("0.0.0.0/0", "::/0")
    if isinstance(value, dict):
        return any(_open(v) for v in value.values())
    return isinstance(value, list) and any(_open(v) for v in value)


def _wildcard(value) -> bool:
    """Whether a policy document allows every action, or anyone."""
    if isinstance(value, list):
        return any(_wildcard(v.get("policy") if isinstance(v, dict) else v) for v in value)
    if not isinstance(value, str):
        return False
    try:
        statements = json.loads(value)["Statement"]
    except (ValueError, KeyError, TypeError):
        return False
    if isinstance(statements, dict):
        statements = [statements]
    for statement in statements if isinstance(statements, list) else []:
        if not isinstance(statement, dict) or statement.get("Effect") != "Allow":
            continue
        actions = statement.get("Action", [])
        principal = statement.get("Principal")
        if isinstance(principal, dict):
            principal = principal.get("AWS")
        if "*" in ([actions] if isinstance(actions, str) else actions) or principal == "*":
            return True
    return False
