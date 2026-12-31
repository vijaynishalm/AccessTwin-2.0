"""Reconstruct the published grants before evaluating any edge removal."""
from collections import defaultdict
from dataclasses import replace
from itertools import combinations

from app.modules.graph_analysis.engine import build_graph
from app.modules.graph_analysis.projection import InvalidSnapshot
from app.modules.identities.inventory import expand
from app.modules.risk_analysis.engine import assess

from .schemas import Change, Impact, Outcome, Recommendations, Simulation

REMOVABLE = {"member_of", "direct_role", "group_role"}
MAX_EDGES_SEARCHED = 8
MAX_RESULTS = 5


class InvalidProposal(ValueError):
    pass


def reconstruct(graph, identities, expected=None):
    links = defaultdict(lambda: defaultdict(set))
    for source, target, relation in graph.edges(keys=True):
        links[relation][source].add(target)
    direct = links["direct_role"]
    inherited = set()
    effective = {}
    for identity in identities:
        groups = set()
        pending = list(links["member_of"][identity])
        roots = set()
        while pending:
            group = pending.pop()
            if group in groups:
                continue
            groups.add(group)
            roots.update(links["group_role"].get(group, ()))
            pending.extend(links["parent_group"].get(group, ()))
        derived = expand(direct[identity], roots, links["composite_role"])
        if expected is not None and derived != expected[identity]:
            raise InvalidSnapshot
        inherited.update((identity, role, "inherited_role") for role in derived)
        effective[identity] = direct[identity] | derived
    return effective, inherited


class Scenario:
    def __init__(self, data, required):
        import networkx as nx

        self.data = data
        self.graph = build_graph(data)
        published = defaultdict(set)
        for source, target, relation in data.edges:
            if relation == "inherited_role":
                published[source].add(target)
                self.graph.remove_edge(source, target, relation)
        if not nx.is_directed_acyclic_graph(self.graph):
            raise InvalidSnapshot
        self.identities = sorted(k for k, n in data.nodes.items() if n["type"] in ("human", "machine"))
        self.roles, _ = reconstruct(self.graph, self.identities, published)
        self.required = {key: set(values) for key, values in required.items()}
        for key, roles in self.required.items():
            if key not in self.roles or not roles <= self.roles[key]:
                raise InvalidProposal
        before = assess(data)
        self.before = {f.finding_id: f for f in before.findings}
        self.scope = dict(organization_id=before.organization_id, snapshot_id=before.snapshot_id,
                          policy_version=before.policy_version, before_count=len(self.before))

    def evaluate(self, changes):
        import networkx as nx

        graph = self.graph.copy()
        impacted = set()
        for change in changes:
            if not graph.has_edge(*change.edge):
                raise InvalidProposal
            # Count everyone who used this assignment before any removals,
            # even when a second path preserves all of their effective roles.
            if change.relationship == "group_role":
                impacted.update(nx.ancestors(self.graph, change.source))
            else:
                impacted.add(change.source)
            graph.remove_edge(*change.edge)
        roles, derived = reconstruct(graph, self.identities)
        projected = replace(self.data, edges=set(graph.edges(keys=True)) | derived)
        after = {f.finding_id: f for f in assess(projected).findings}
        affected = []
        for key in sorted(impacted.intersection(self.identities)):
            lost = sorted(self.required[key] - roles[key]) if key in self.required else None
            affected.append(Impact(identity_id=key, removed=sorted(self.roles[key] - roles[key]),
                                   preserved=sorted(roles[key]), required_lost=lost))
        safety = "declared_access_preserved"
        if not affected or any(i.required_lost is None for i in affected):
            safety = "unknown"
        if any(i.required_lost for i in affected):
            safety = "required_access_lost"
        return Outcome(changes=changes, affected=affected, safety=safety,
                       resolved=[f for k, f in self.before.items() if k not in after],
                       introduced=[f for k, f in after.items() if k not in self.before],
                       remaining_count=len(after))

    def simulate(self, changes):
        return Simulation(**self.scope, result=self.evaluate(changes))

    def candidates(self, identity):
        import networkx as nx

        if identity not in self.roles:
            raise InvalidProposal
        targets = {role.role_id for f in self.before.values() if f.identity_id == identity
                   for role in f.evidence.roles}
        # Follow only grant paths. Client ownership and service links grant nothing.
        causal = nx.DiGraph()
        causal.add_node(identity)
        for u, v, rel in self.graph.edges(keys=True):
            if rel in REMOVABLE or rel in {"parent_group", "composite_role"}:
                causal.add_edge(u, v, relation=rel)
        reachable = nx.descendants(causal, identity) | {identity}
        relevant = set(targets)
        stack = list(targets)
        while stack:
            for parent in causal.predecessors(stack.pop()):
                if parent not in relevant:
                    relevant.add(parent)
                    stack.append(parent)
        edges = [Change(source=u, target=v, relationship=rel)
                 for u, v, rel in causal.edges(data="relation")
                 if u in reachable and v in relevant and rel in REMOVABLE]
        return sorted(edges, key=lambda c: (c.relationship == "group_role", c.edge))

    def recommend(self, identity):
        edges = self.candidates(identity)
        pool = edges[:MAX_EDGES_SEARCHED]
        accepted = []
        single_resolutions = {}
        evaluated = rejected = unknown = 0
        for size in (1, 2):
            for changes in combinations(pool, size):
                outcome = self.evaluate(list(changes))
                evaluated += 1
                if outcome.safety == "required_access_lost":
                    rejected += 1
                elif outcome.safety == "unknown":
                    unknown += 1
                elif not outcome.introduced and any(f.identity_id == identity for f in outcome.resolved):
                    resolved = {f.finding_id for f in outcome.resolved}
                    if size == 1:
                        single_resolutions[changes[0]] = resolved
                    elif any(resolved <= single_resolutions.get(c, set()) for c in changes):
                        continue
                    accepted.append(outcome)

        def rank(item):
            return (-len(item.resolved), len(item.affected), len(item.changes),
                    sum(len(i.removed) for i in item.affected), [c.edge for c in item.changes])

        best = sorted(accepted, key=rank)[:MAX_RESULTS]
        return Recommendations(**self.scope, identity_id=identity, evaluated=evaluated,
                               eligible_edges=len(edges), search_truncated=len(edges) > len(pool),
                               rejected_required=rejected, rejected_unknown=unknown,
                               safety_unknown=identity not in self.required or bool(unknown),
                               recommendations=best)
