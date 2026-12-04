"""Write the two fictitious example states. The second is the first after some drift."""

import copy
import json
from pathlib import Path

OUT = Path(__file__).parent.parent / "src/tfviz/site/examples"


def resource(address: str, deps=(), count=1, **attributes) -> dict:
    """`address` is like "module.a.module.b.aws_x.name" or "...data.aws_x.name"."""
    parts = address.split(".")
    kind, name = parts[-2:]
    rest = parts[:-2]
    mode = "managed"
    if rest and rest[-1] == "data":
        mode, rest = "data", rest[:-1]
    instances = [
        {
            **({"index_key": i} if count > 1 else {}),
            "attributes": {"name": f"{name}-{i}", **attributes},
            "dependencies": sorted(deps),
        }
        for i in range(count)
    ]
    found = {"mode": mode, "type": kind, "name": name, "instances": instances}
    return {"module": ".".join(rest), **found} if rest else found


def platform() -> list[dict]:
    out: list[dict] = []

    def add(address, *deps, **kwargs):
        out.append(resource(address, deps, **kwargs))
        return address

    region = add("data.aws_region.current")
    kms = add("aws_kms_key.main", region, rotation=True)

    net = "module.network"
    vpc = add(f"{net}.aws_vpc.main", region, cidr_block="10.0.0.0/16")
    igw = add(f"{net}.aws_internet_gateway.main", vpc)
    public = add(f"{net}.module.subnets.aws_subnet.public", vpc, count=3)
    private = add(f"{net}.module.subnets.aws_subnet.private", vpc, count=3)
    isolated = add(f"{net}.module.subnets.aws_subnet.isolated", vpc, count=3)
    eip = add(f"{net}.module.nat.aws_eip.nat", igw, count=3)
    nat = add(f"{net}.module.nat.aws_nat_gateway.main", eip, public, count=3)
    routes = add(f"{net}.module.subnets.aws_route_table.private", vpc, nat, count=3)
    add(f"{net}.module.subnets.aws_route_table_association.private", routes, private, count=3)

    sec = "module.security"
    alb_sg = add(f"{sec}.aws_security_group.alb", vpc, ingress=["443"])
    node_sg = add(f"{sec}.aws_security_group.nodes", vpc, alb_sg, ingress=["8080"])
    db_sg = add(f"{sec}.aws_security_group.database", vpc, node_sg, ingress=["5432"])
    cluster_role = add(f"{sec}.module.iam.aws_iam_role.cluster")
    node_role = add(f"{sec}.module.iam.aws_iam_role.node")
    cluster_policy = add(f"{sec}.module.iam.aws_iam_role_policy_attachment.cluster", cluster_role)
    node_policy = add(f"{sec}.module.iam.aws_iam_role_policy_attachment.node", node_role, count=3)

    eks = "module.eks"
    logs = add(f"{eks}.aws_cloudwatch_log_group.cluster", kms, retention_in_days=30)
    cluster = add(
        f"{eks}.aws_eks_cluster.main",
        private, cluster_role, cluster_policy, logs, kms,
        version="1.31",
    )  # fmt: skip
    oidc = add(f"{eks}.aws_iam_openid_connect_provider.main", cluster)
    general = add(
        f"{eks}.module.node_groups.aws_launch_template.general",
        node_sg, cluster, instance_type="m6i.large",
    )  # fmt: skip
    nodes = add(
        f"{eks}.module.node_groups.aws_eks_node_group.general",
        general, node_role, node_policy, private,
        desired_size=3,
    )  # fmt: skip
    add(f"{eks}.module.node_groups.aws_eks_node_group.spot", cluster, node_role, private)
    add(f"{eks}.module.addons.aws_eks_addon.cni", cluster, nodes, addon_version="1.18")
    add(f"{eks}.module.addons.aws_eks_addon.dns", cluster, nodes, addon_version="1.11")

    data = "module.data"
    db_subnets = add(f"{data}.module.postgres.aws_db_subnet_group.main", isolated)
    secret = add(f"{data}.module.postgres.aws_secretsmanager_secret.password", kms)
    database = add(
        f"{data}.module.postgres.aws_rds_cluster.main",
        db_subnets, db_sg, secret, kms,
        engine_version="16.4", master_password="example-only", backup_retention_period=14,
    )  # fmt: skip
    add(f"{data}.module.postgres.aws_rds_cluster_instance.main", database, count=2)
    cache_subnets = add(f"{data}.module.redis.aws_elasticache_subnet_group.main", isolated)
    cache = add(
        f"{data}.module.redis.aws_elasticache_replication_group.main",
        cache_subnets, db_sg, kms,
        node_type="cache.r7g.large",
    )  # fmt: skip
    assets = add(f"{data}.module.storage.aws_s3_bucket.assets", region)
    add(f"{data}.module.storage.aws_s3_bucket_versioning.assets", assets, status="Enabled")
    add(f"{data}.module.storage.aws_s3_bucket_public_access_block.assets", assets, block=True)

    edge = "module.edge"
    cert = add(f"{edge}.aws_acm_certificate.main")
    alb = add(f"{edge}.aws_lb.main", public, alb_sg)
    listener = add(f"{edge}.aws_lb_listener.https", alb, cert, ssl_policy="TLS13")
    cdn = add(f"{edge}.aws_cloudfront_distribution.main", alb, assets, cert)
    add(f"{edge}.aws_route53_record.app", cdn)

    queues = {}
    for service in ("checkout", "catalog", "orders"):
        app = f"module.{service}"
        repo = add(f"{app}.aws_ecr_repository.main", kms)
        role = add(f"{app}.aws_iam_role.service", oidc)
        queue = add(f"{app}.module.queue.aws_sqs_queue.main", kms, visibility_timeout=30)
        add(f"{app}.module.queue.aws_sqs_queue.dead_letter", kms)
        queues[service] = queue
        target = add(f"{app}.aws_lb_target_group.main", vpc)
        add(f"{app}.aws_lb_listener_rule.main", listener, target)
        add(f"{app}.aws_iam_role_policy.access", role, queue, database, cache)
        add(f"{app}.kubernetes_deployment.main", repo, role, nodes, target, replicas=3)

    obs = "module.observability"
    topic = add(f"{obs}.aws_sns_topic.alerts", kms)
    add(f"{obs}.aws_cloudwatch_metric_alarm.database", topic, database, threshold=80)
    add(f"{obs}.aws_cloudwatch_metric_alarm.queues", topic, *queues.values(), threshold=100)
    add(f"{obs}.aws_cloudwatch_dashboard.main", alb, cluster, database)
    return out


def drifted(resources: list[dict]) -> list[dict]:
    """Hand edits, an upgrade, a new service dependency and some cleanup."""
    result = copy.deepcopy(resources)
    by_address = {
        ".".join(
            p for p in (r.get("module"), "data" if r["mode"] == "data" else "", r["type"], r["name"])
            if p
        ): r
        for r in result
    }  # fmt: skip

    def change(address, **attributes):
        for instance in by_address[address]["instances"]:
            instance["attributes"].update(attributes)

    change("module.security.aws_security_group.database", ingress=["5432", "22"])
    change("module.eks.aws_eks_cluster.main", version="1.32")
    change("module.eks.module.node_groups.aws_launch_template.general", instance_type="m6i.2xlarge")
    change("module.data.module.postgres.aws_rds_cluster.main", backup_retention_period=1)
    change("module.checkout.kubernetes_deployment.main", replicas=12)

    for address in (
        "module.data.module.storage.aws_s3_bucket_public_access_block.assets",
        "module.observability.aws_cloudwatch_metric_alarm.database",
        "module.eks.module.node_groups.aws_eks_node_group.spot",
    ):
        result.remove(by_address[address])

    waf = "module.edge.module.waf.aws_wafv2_web_acl.main"
    result.append(resource(waf, ["module.edge.aws_lb.main"]))
    result.append(
        resource(
            "module.edge.module.waf.aws_wafv2_web_acl_association.main",
            [waf, "module.edge.aws_lb.main"],
        )
    )
    result.append(
        resource("module.security.aws_security_group_rule.debug", ["module.security.aws_security_group.nodes"])
    )  # fmt: skip
    for instance in by_address["module.orders.aws_iam_role_policy.access"]["instances"]:
        instance["dependencies"].append("module.catalog.module.queue.aws_sqs_queue.main")
    return result


def render(resources: list[dict], serial: int) -> str:
    state = {"version": 4, "serial": serial, "resources": resources}
    return json.dumps(state, indent=1) + "\n"


def examples() -> dict[str, str]:
    base = platform()
    return {
        "platform.tfstate": render(base, 41),
        "platform-drifted.tfstate": render(drifted(base), 42),
    }


def provider_upgrade(version: int) -> list[dict]:
    """The same infrastructure as stored by AWS provider 3.x or 5.x.

    Follows breaking changes from the 4.0 and 5.0 upgrade guides, much simplified.
    """
    new = version >= 5
    out: list[dict] = []

    def add(address, *deps, schema=0, count=1, **attributes):
        found = resource(address, deps, count=count, **attributes)
        for i, instance in enumerate(found["instances"]):
            instance["schema_version"] = schema
            instance["attributes"].setdefault("id", f"{address.rsplit('.', 1)[1]}-{i}")
        found["provider"] = 'provider["registry.terraform.io/hashicorp/aws"]'
        out.append(found)
        return address

    vpc = add("module.network.aws_vpc.main", schema=1, cidr_block="10.0.0.0/16")
    subnet = add("module.network.aws_subnet.private", vpc, schema=1, count=3)
    eip = "module.network.aws_eip.nat"
    add(eip, vpc, count=3, **({"vpc": True, "domain": "vpc"} if new else {"vpc": True}))
    add("module.network.aws_nat_gateway.main", eip, subnet, count=3)

    sg = add("module.data.aws_security_group.database", vpc, schema=1, ingress=["5432"])
    db_subnets = add("module.data.aws_db_subnet_group.main", subnet)
    database = add(
        "module.data.aws_db_instance.main",
        sg, db_subnets,
        schema=2 if new else 1,
        engine="postgres",
        **{"db_name" if new else "name": "orders"},
    )  # fmt: skip
    if new:  # 5.0 removed "name" in favour of "db_name"
        for instance in out[-1]["instances"]:
            del instance["attributes"]["name"]
    cache_settings = (
        {"num_cache_clusters": 2, "description": "sessions"}
        if new
        else {"number_cache_clusters": 2, "replication_group_description": "sessions"}
    )
    cache = add(
        "module.data.aws_elasticache_replication_group.main",
        sg, db_subnets,
        schema=2 if new else 1,
        **cache_settings,
    )  # fmt: skip

    bucket = add("module.storage.aws_s3_bucket.assets", bucket="assets", versioning=True)
    # 4.0 moved bucket settings out into resources of their own
    if new:
        for kind in ("versioning", "acl", "server_side_encryption_configuration"):
            add(f"module.storage.aws_s3_bucket_{kind}.assets", bucket, id="assets")
        add("module.storage.aws_s3_bucket_lifecycle_configuration.assets", bucket, id="assets")
    object_type = "aws_s3_object" if new else "aws_s3_bucket_object"
    add(f"module.storage.{object_type}.index", bucket, id="index.html", key="index.html")

    target = add("module.app.aws_lb_target_group.main", vpc)
    group = add("module.app.aws_autoscaling_group.main", subnet, database, cache)
    add(
        "module.app.aws_autoscaling_attachment.main",
        group, target,
        **{"lb_target_group_arn" if new else "alb_target_group_arn": "arn:example"},
    )  # fmt: skip
    return out


def upgrade_examples() -> dict[str, str]:
    return {
        "upgrade-aws-v3.tfstate": render(provider_upgrade(3), 7),
        "upgrade-aws-v5.tfstate": render(provider_upgrade(5), 8),
    }


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in {**examples(), **upgrade_examples()}.items():
        (OUT / name).write_text(text)
