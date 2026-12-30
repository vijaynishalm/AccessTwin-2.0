"""NetworkX graph construction and stable JSON projection."""
from collections import Counter

from .projection import EVIDENCE, NODE_TYPES, Projection


def build_graph(data: Projection):
    import networkx as nx

    graph = nx.MultiDiGraph()
    graph.add_nodes_from(data.nodes.items())
    for source, target, relation in data.edges:
        graph.add_edge(source, target, key=relation, evidence=EVIDENCE[relation])
    return graph


def render(data: Projection) -> dict:
    import networkx as nx

    graph = build_graph(data)
    snapshot = data.snapshot
    nodes = [
        dict(id=key, **graph.nodes[key], degree=graph.degree[key],
             in_degree=graph.in_degree[key], out_degree=graph.out_degree[key])
        for key in sorted(graph)
    ]
    edges = [
        dict(id=f"{source}|{relation}|{target}", source=source, target=target,
             relationship=relation, evidence=graph[source][target][relation]["evidence"])
        for source, target, relation in sorted(graph.edges(keys=True))
    ]
    types = Counter(n["type"] for n in nodes)
    relationships = Counter(e["relationship"] for e in edges)
    return {
        "snapshot": dict(organization_id=snapshot.organization_id, snapshot_id=snapshot.snapshot_id,
                         published_at=snapshot.published_at),
        "nodes": nodes,
        "edges": edges,
        "metrics": {
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "nodes_by_type": {key: types[key] for key in NODE_TYPES},
            "edges_by_relationship": {key: relationships[key] for key in EVIDENCE},
            "weakly_connected_components": nx.number_weakly_connected_components(graph),
        },
    }
