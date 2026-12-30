"""Read Task 013's multigraph without expanding or inferring permissions."""
from collections import Counter, defaultdict
from uuid import uuid5

from app.modules.graph_analysis.engine import build_graph
from app.modules.graph_analysis.projection import InvalidSnapshot, Projection

from .policy import Approval, DEFAULT_POLICY, Policy, RoleRef, Rule, Severity
from .rules import evaluate
from .schemas import Assessment, Evidence, Finding, RoleEvidence


def role_catalog(graph, names):
    """Qualify each role by its owning client or the current organization's realm."""
    catalog = {}
    seen = set()
    for key, node in graph.nodes(data=True):
        if node["type"] != "role":
            continue
        owners = [source for source, _, relation in graph.in_edges(key, keys=True)
                  if relation == "owns_role"]
        if len(owners) > 1:
            raise InvalidSnapshot
        owner = owners[0] if owners else None
        ref = RoleRef(client=names[owner] if owner else None, name=names[key])
        if ref in seen:
            raise InvalidSnapshot
        seen.add(ref)
        catalog[key] = (ref, owner)
    return catalog


def assignments(graph, catalog, identity, org, policy):
    flags = defaultdict(set)
    service = None
    for _, target, relation in graph.out_edges(identity, keys=True):
        if relation in ("direct_role", "inherited_role"):
            flags[target].add(relation)
        elif relation == "service_account_of":
            if service is not None:
                raise InvalidSnapshot
            service = target

    grants = {}
    for key in sorted(flags):
        ref, owner = catalog[key]
        status = "unclassified"
        if ref in policy.privileged:
            approval = Approval(organization_id=org, identity_id=identity, role=ref)
            status = "approved" if approval in policy.approvals else "unapproved"
        grants[ref] = RoleEvidence(
            role_id=key, scope="client" if owner else "realm", client_id=owner,
            client=graph.nodes[owner]["label"] if owner else None, name=graph.nodes[key]["label"],
            direct="direct_role" in flags[key], inherited="inherited_role" in flags[key],
            privilege_status=status,
        )
    return service, grants


def assess(data: Projection, policy: Policy = DEFAULT_POLICY) -> Assessment:
    snapshot = data.snapshot
    org = snapshot.organization_id
    graph = build_graph(data)
    catalog = role_catalog(graph, data.resource_names)
    findings = []
    severities = dict(policy.severities)
    scope = dict(organization_id=org, snapshot_id=snapshot.snapshot_id, policy_version=policy.version)
    for identity in sorted(graph):
        node = graph.nodes[identity]
        kind = node["type"]
        if kind not in ("human", "machine"):
            continue
        service, grants = assignments(graph, catalog, identity, org, policy)
        if (service is not None) != (kind == "machine"):
            raise InvalidSnapshot
        for match in evaluate(policy, kind, node["enabled"], grants):
            # One finding per rule and identity, except one per conflicting pair for R004.
            pair = [g.role_id for g in match.roles] if match.rule == Rule.CONFLICT else []
            key = "|".join([str(snapshot.snapshot_id), identity, match.rule.value, *pair, policy.version])
            findings.append(Finding(
                **scope, finding_id=uuid5(org, key), rule_id=match.rule, identity_id=identity,
                identity_type=kind, severity=severities[match.rule], explanation=match.explanation,
                recommended_action=match.action,
                evidence=Evidence(enabled=node["enabled"], service_client_id=service,
                                  roles=list(match.roles), count=len(match.roles), limit=match.limit),
            ))
    counts = Counter(f.severity for f in findings)
    return Assessment(**scope, findings=findings, evaluated_rules=sorted(policy.enabled),
                      severity_counts={s: counts[s] for s in Severity})
