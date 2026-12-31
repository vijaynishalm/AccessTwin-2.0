"""Independent checks for the published demo graph. No backend imports or I/O."""
from collections import defaultdict
from graphlib import TopologicalSorter
import json

if __package__:
    from .risk_verification import VERSION, canonical, expected_findings, unique_fields
else:
    from risk_verification import VERSION, canonical, expected_findings, unique_fields

REMOVALS = {"direct_role", "member_of", "group_role"}


def closure(edges):
    """Compute reachable groups and roles bottom-up, excluding derived edges."""
    links = defaultdict(set)
    for source, target, relation in edges:
        if relation in REMOVALS | {"parent_group", "composite_role"}:
            links[source].add(target)
    reached = defaultdict(set)
    for source in TopologicalSorter(links).static_order():
        for target in links[source]:
            reached[source].add(target)
            reached[source].update(reached[target])
    return reached


def roles(keys):
    return {key for key in keys if key.startswith("role:")}


def grants(edges, reached):
    derived = set()
    for source, target, relation in edges:
        if relation in {"direct_role", "member_of"}:
            derived.update((source, role, "inherited_role") for role in roles(reached[target]))
    return derived


def edge_dict(edge):
    source, target, relationship = edge
    return dict(source=source, target=target, relationship=relationship)


def plan(graph, own, snapshot):
    identities = sorted(n["id"] for n in graph["nodes"] if n["type"] in ("human", "machine"))
    edges = {(e["source"], e["target"], e["relationship"]) for e in graph["edges"]}
    published = {e for e in edges if e[2] == "inherited_role"}
    base = edges - published
    before = closure(base)
    if grants(base, before) != published:
        raise ValueError
    findings = expected_findings(graph, own, snapshot)
    scope = dict(organization_id=str(own), snapshot_id=snapshot, policy_version=VERSION,
                 before_count=len(findings))
    # One representative per relationship, plus a real loss and an alternative
    # path if the first examples did not already exercise those cases.
    covered = set()
    cases = []
    for edge in sorted(base):
        source, target, relation = edge
        if relation not in REMOVALS:
            continue
        affected = [i for i in identities if i == source or source in before[i]]
        if not affected:
            continue
        remaining = base - {edge}
        after = closure(remaining)
        via_edge = roles(before[target] | {target})
        impacts = []
        checks = {relation}
        for key in affected:
            kept = roles(after[key])
            lost = roles(before[key]) - kept
            if lost:
                checks.add("loss")
            if kept & via_edge:
                checks.add("alternative")
            impacts.append(dict(identity_id=key, removed=sorted(lost), preserved=sorted(kept),
                                required_lost=None))
        if checks <= covered:
            continue
        covered.update(checks)
        projected = dict(nodes=graph["nodes"],
                         edges=[edge_dict(e) for e in remaining | grants(remaining, after)])
        final = expected_findings(projected, own, snapshot)
        changes = [edge_dict(edge)]
        outcome = dict(changes=changes, affected=impacts, safety="unknown",
                       remaining_count=len(final),
                       resolved=[v for k, v in findings.items() if k not in final],
                       introduced=[v for k, v in final.items() if k not in findings])
        cases.append((dict(changes=changes), dict(**scope, result=outcome)))
    if not cases:
        raise ValueError
    identity = min((f["identity_id"] for f in findings.values()),
                   default=cases[0][1]["result"]["affected"][0]["identity_id"])
    evidence = {r["role_id"] for f in findings.values() if f["identity_id"] == identity
                for r in f["evidence"]["roles"]}
    count = sum(1 for source, target, relation in base
                if relation in REMOVALS and (source == identity or source in before[identity])
                and (target in evidence or before[target] & evidence))
    # With no declared requirements every trial must abstain, including pairs.
    size = min(8, count)
    trials = size * (size + 1) // 2
    report = dict(**scope, identity_id=identity, eligible_edges=count, evaluated=trials,
                  search_truncated=count > size, rejected_unknown=trials, rejected_required=0,
                  safety_unknown=True, recommendations=[])
    return cases, report, "alternative" in covered


def validate(body, expected):
    data = json.loads(body, object_pairs_hook=unique_fields)
    if "result" in expected:
        for field in ("resolved", "introduced"):
            for response in (data, expected):
                response["result"][field].sort(key=lambda f: f["finding_id"])
    return canonical(data) == canonical(expected)
