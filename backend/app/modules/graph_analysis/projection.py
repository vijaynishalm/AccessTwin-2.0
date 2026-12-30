"""Bounded, tenant-scoped projection of an immutable published inventory."""
from collections import Counter
from dataclasses import dataclass, field
import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.identities import models as m
from app.modules.identities.sync import history

MAX_NODES = 5000
MAX_EDGES = 20000
NODE_TYPES = ("human", "machine", "group", "role", "client")
EVIDENCE = {
    "member_of": "sync_memberships",
    "parent_group": "sync_groups.parent_id",
    "direct_role": "sync_identity_roles.direct",
    "inherited_role": "sync_identity_roles.inherited",
    "group_role": "sync_group_roles",
    "composite_role": "sync_composites",
    "owns_role": "sync_roles.client_id",
    "service_account_of": "sync_identities.service_client_id",
}


class InvalidSnapshot(Exception):
    pass


class GraphTooLarge(Exception):
    pass


@dataclass
class Projection:
    snapshot: m.Snapshot
    nodes: dict[str, dict] = field(default_factory=dict)
    edges: set[tuple[str, str, str]] = field(default_factory=set)
    # Exact policy keys must never be inferred from sanitized presentation labels.
    # Kept separate from public graph attributes and excluded from repr.
    resource_names: dict[str, str] = field(default_factory=dict, repr=False)

    def node(self, kind, row, label, **attributes):
        if len(self.nodes) >= MAX_NODES:
            raise GraphTooLarge
        if not re.fullmatch(r"[A-Za-z0-9_:-]{1,255}", row.id):
            raise InvalidSnapshot
        key = f"{kind}:{row.id}"
        if key in self.nodes:
            raise InvalidSnapshot
        if kind in ("role", "client"):
            if not label or not label.strip() or not label.isprintable() or len(label) > 255:
                raise InvalidSnapshot
            self.resource_names[key] = label
        # Only use short display text from projected fields. Never serialize ORM rows.
        if (not label or len(label) > 255 or not label.isprintable() or "@" in label
                or (kind == "human" and label != row.id
                    and not re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]{0,254}", label))
                or label.startswith(("Bearer ", "eyJ", "-----BEGIN"))):
            label = key
        self.nodes[key] = dict(type=kind, label=label, **attributes)
        return key

    def edge(self, source, target, relation):
        if source not in self.nodes or target not in self.nodes:
            raise InvalidSnapshot
        key = (source, target, relation)
        if key in self.edges:
            raise InvalidSnapshot
        if len(self.edges) >= MAX_EDGES:
            raise GraphTooLarge
        self.edges.add(key)


def load(session: Session, org: UUID, snapshot_id: UUID | None = None) -> Projection | None:
    query = history(org)
    if snapshot_id is not None:
        query = query.where(m.Snapshot.snapshot_id == snapshot_id)
    snapshot = session.scalar(query.limit(1))
    if snapshot is None:
        return None

    expected = dict(human=snapshot.humans, machine=snapshot.services, group=snapshot.groups,
                    role=snapshot.roles, client=snapshot.clients)
    if min(expected.values()) < 0:
        raise InvalidSnapshot
    if sum(expected.values()) > MAX_NODES:
        raise GraphTooLarge
    graph = Projection(snapshot)

    def rows(model, *, edges=False):
        remaining = MAX_EDGES - len(graph.edges) if edges else MAX_NODES - len(graph.nodes)
        statement = select(model).where(
            model.organization_id == org, model.snapshot_id == snapshot.snapshot_id
        ).limit(remaining + 1)
        return session.scalars(statement)

    identities = {}
    for row in rows(m.Client):
        graph.node("client", row, row.name)
    for row in rows(m.Identity):
        machine = row.service_client_id is not None
        key = graph.node("machine" if machine else "human", row, row.display_label,
                         enabled=row.enabled)
        identities[row.id] = key
        if machine:
            graph.edge(key, f"client:{row.service_client_id}", "service_account_of")
    parents = []
    for row in rows(m.Group):
        key = graph.node("group", row, row.name)
        if row.parent_id is not None:
            parents.append((key, f"group:{row.parent_id}"))
    for child, parent in parents:
        graph.edge(child, parent, "parent_group")
    for row in rows(m.Role):
        key = graph.node("role", row, row.name)
        if row.client_id is not None:
            graph.edge(f"client:{row.client_id}", key, "owns_role")

    actual = Counter(node["type"] for node in graph.nodes.values())
    if any(actual[kind] != count for kind, count in expected.items()):
        raise InvalidSnapshot

    for row in rows(m.Membership, edges=True):
        graph.edge(identities.get(row.identity_id), f"group:{row.group_id}", "member_of")
    for row in rows(m.GroupRole, edges=True):
        graph.edge(f"group:{row.group_id}", f"role:{row.role_id}", "group_role")
    for row in rows(m.Composite, edges=True):
        graph.edge(f"role:{row.role_id}", f"role:{row.child_id}", "composite_role")
    for row in rows(m.IdentityRole, edges=True):
        source = identities.get(row.identity_id)
        target = f"role:{row.role_id}"
        if not (row.direct or row.inherited):
            raise InvalidSnapshot
        if row.direct:
            graph.edge(source, target, "direct_role")
        if row.inherited:
            graph.edge(source, target, "inherited_role")
    return graph
