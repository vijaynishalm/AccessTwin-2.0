"""Feature extraction accepts a single scoped projection, never labels or split metadata."""
from collections import Counter, defaultdict
from statistics import mean, pstdev

from app.modules.graph_analysis.engine import build_graph
from app.modules.graph_analysis.projection import Projection
from app.modules.risk_analysis.engine import role_catalog
from app.modules.risk_analysis.policy import DEFAULT_POLICY


COLUMNS = {
    "is_machine": ("binary", "1 for a service account, 0 for a human"),
    "enabled": ("binary", "Snapshot enabled flag"),
    "effective_role_count": ("integer", "Distinct direct or inherited roles"),
    "direct_role_count": ("integer", "Distinct direct assignments"),
    "inherited_role_count": ("integer", "Distinct inherited assignments"),
    "privileged_role_count": ("integer", "Effective roles in the exact privileged catalog"),
    "group_membership_count": ("integer", "Direct membership edges, excluding ancestor groups"),
    "accessible_client_count": ("integer", "Distinct owners of effective client roles, a structural proxy"),
    "in_degree": ("integer", "Incoming graph edges"),
    "out_degree": ("integer", "Outgoing graph edges"),
    "degree": ("integer", "Sum of incoming and outgoing edges"),
    "peer_role_count_z": ("float", "Leave-one-out role count deviation, scale floor one role"),
    "peer_client_count_z": ("float", "Leave-one-out client count deviation, scale floor one client"),
    "peer_role_rarity": ("float", "Mean fraction of peers without each assigned role"),
}


def deviation(value, others):
    return round((value - mean(others)) / max(1.0, pstdev(others)), 6)


def extract(data: Projection):
    graph = build_graph(data)
    catalog = role_catalog(graph, data.resource_names)
    features, roles = {}, {}
    cohorts = defaultdict(list)
    for key, node in sorted(graph.nodes(data=True)):
        kind = node["type"]
        if kind not in ("human", "machine"):
            continue
        links = defaultdict(set)
        for _, target, relation in graph.out_edges(key, keys=True):
            links[relation].add(target)
        direct, inherited = links["direct_role"], links["inherited_role"]
        roles[key] = effective = direct | inherited
        groups = links["member_of"]
        clients = {catalog[r][1] for r in effective} - {None}
        features[key] = dict(
            is_machine=int(kind == "machine"), enabled=int(node["enabled"]),
            effective_role_count=len(effective), direct_role_count=len(direct),
            inherited_role_count=len(inherited),
            privileged_role_count=sum(catalog[r][0] in DEFAULT_POLICY.privileged for r in effective),
            group_membership_count=len(groups), accessible_client_count=len(clients),
            in_degree=graph.in_degree[key], out_degree=graph.out_degree[key], degree=graph.degree[key],
        )
        cohorts[kind, frozenset(groups)].append(key)

    # Peer data never crosses a projection boundary. Singleton cohorts use same-kind peers.
    by_kind = defaultdict(list)
    for (kind, _), members in cohorts.items():
        by_kind[kind].extend(members)
    for (kind, _), members in cohorts.items():
        pool = members if len(members) > 1 else by_kind[kind]
        frequency = Counter(role for i in pool for role in roles[i])
        for key in members:
            others = [features[i] for i in pool if i != key]
            row = features[key]
            for field, output in (("effective_role_count", "peer_role_count_z"),
                                  ("accessible_client_count", "peer_client_count_z")):
                row[output] = deviation(row[field], [x[field] for x in others]) if others else 0.0
            absent = sum(len(pool) - frequency[r] for r in roles[key])
            denominator = len(others) * len(roles[key])
            row["peer_role_rarity"] = round(absent / denominator, 6) if denominator else 0.0
    return features
