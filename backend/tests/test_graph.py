"""Synthetic inventories only, with no external database or identity provider."""
from datetime import datetime, timezone
import sys
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert
from sqlalchemy.pool import StaticPool

from app.api.v1.router import router
from app.core.database import Base, Database
from app.modules.authentication.authorization import Access, Permission, effective_access
from app.modules.graph_analysis import engine, projection
from app.modules.identities import models as m
from app.modules.organizations.models import Organization

ORG, OTHER, SID, OLD, FOREIGN = (UUID(int=i) for i in range(1, 6))
PATH = f"/api/v1/organizations/{ORG}/graph"


def seed(session, org, sid, day, populated=False):
    scope = dict(organization_id=org, snapshot_id=sid)

    def add(model, **values):
        session.execute(insert(model.__table__), {**scope, **values})

    n = int(populated)
    add(m.Snapshot, published_at=datetime(2026, 1, day, tzinfo=timezone.utc),
        humans=n, services=n, groups=2*n, clients=2*n, roles=2*n)
    if not populated:
        return
    # Reuse the same local ID across types to exercise qualification.
    add(m.Client, id="one", name="demo-app")
    add(m.Client, id="isolated", name="standalone")
    add(m.Identity, id="one", enabled=True, display_label="private@example.invalid")
    add(m.Identity, id="bot", enabled=False, service_client_id="one", display_label="demo-app")
    add(m.Group, id="root", name="Root")
    add(m.Group, id="one", name="Team", parent_id="root")
    add(m.Role, id="one", name="Read", client_id="one")
    add(m.Role, id="parent", name="Bundle")
    add(m.GroupRole, group_id="root", role_id="parent")
    add(m.Membership, identity_id="one", group_id="one")
    add(m.Composite, role_id="parent", child_id="one")
    add(m.IdentityRole, identity_id="one", role_id="one", direct=True, inherited=True)


@pytest.fixture
def db():
    sqlite = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(sqlite)
    database = Database(sqlite)
    with database.sessions.begin() as session:
        for org, name in [(ORG, "local"), (OTHER, "foreign")]:
            session.add(Organization(id=org, slug=name, name=name, keycloak_realm=name))
        session.flush()
        seed(session, ORG, SID, 2, True)
        seed(session, ORG, OLD, 1)
        seed(session, OTHER, SID, 3)
        seed(session, OTHER, FOREIGN, 4, True)
    yield database
    sqlite.dispose()


@pytest.fixture
def client(db):
    app = FastAPI()
    app.include_router(router)
    app.state.database = db
    app.dependency_overrides[effective_access] = lambda: Access(
        organization_id=ORG, permissions=(Permission.VIEW_IDENTITIES,))
    with TestClient(app) as http:
        yield http


def test_projection(db):
    with db.sessions() as session:
        data = projection.load(session, ORG)
        assert data.snapshot.snapshot_id == SID
        assert set(data.nodes) == {"human:one", "machine:bot", "client:one", "client:isolated",
                                   "group:one", "group:root", "role:one", "role:parent"}
        assert data.nodes["human:one"]["label"] == "human:one"
        assert data.nodes["machine:bot"]["enabled"] is False
        assert data.edges == {
            ("human:one", "group:one", "member_of"),
            ("group:one", "group:root", "parent_group"),
            ("human:one", "role:one", "direct_role"),
            ("human:one", "role:one", "inherited_role"),
            ("group:root", "role:parent", "group_role"),
            ("role:parent", "role:one", "composite_role"),
            ("client:one", "role:one", "owns_role"),
            ("machine:bot", "client:one", "service_account_of"),
        }
        with pytest.raises(projection.InvalidSnapshot):
            data.edge("human:one", "role:one", "direct_role")
        with pytest.raises(projection.InvalidSnapshot):
            data.edge("human:one", "role:missing", "direct_role")


def test_scope_and_empty(db):
    with db.sessions() as session:
        for org, sid in [(ORG, OLD), (OTHER, SID)]:
            empty = projection.load(session, org, sid)
            assert not empty.nodes and not empty.edges
        assert projection.load(session, ORG, FOREIGN) is None
        assert projection.load(session, UUID(int=100)) is None


@pytest.mark.parametrize("label", [None, "Full Name", "5551234567", "Bearer private", "eyJ.fake.token"])
def test_private_label_fallback(db, label):
    with db.sessions.begin() as session:
        session.get(m.Identity, (ORG, SID, "one")).display_label = label
        data = projection.load(session, ORG)
        assert data.nodes["human:one"]["label"] == "human:one"


def test_counts_must_match(db):
    with db.sessions.begin() as session:
        session.get(m.Snapshot, (ORG, SID)).services = 0
        with pytest.raises(projection.InvalidSnapshot):
            projection.load(session, ORG)


def test_authorization(client):
    assert client.get(PATH.replace(str(ORG), str(OTHER))).status_code == 403
    assert client.get(PATH, params={"snapshot_id": str(FOREIGN)}).status_code == 404
    assert client.get(PATH, params={"snapshot_id": "invalid"}).status_code == 422
    assert client.post(PATH).status_code == 405
    client.app.dependency_overrides[effective_access] = lambda: Access(
        organization_id=ORG, permissions=())
    assert client.get(PATH).status_code == 403


@pytest.mark.parametrize("limit", ["MAX_NODES", "MAX_EDGES"])
def test_limits(client, monkeypatch, limit):
    monkeypatch.setattr(projection, limit, 7)
    response = client.get(PATH)
    assert response.status_code == 413 and "nodes" not in response.json()


def test_corruption(client, db):
    # This in-memory fixture allows a deliberately broken foreign key.
    with db.sessions.begin() as session:
        session.add(m.Membership(organization_id=ORG, snapshot_id=SID,
                                 identity_id="one", group_id="missing"))
    assert client.get(PATH).status_code == 409


def test_missing_engine(client, monkeypatch):
    monkeypatch.setitem(sys.modules, "networkx", None)
    assert client.get(PATH).status_code == 503


def test_networkx_metrics(db):
    nx = pytest.importorskip("networkx")
    with db.sessions() as session:
        data = projection.load(session, ORG)
        graph = engine.build_graph(data)
        assert isinstance(graph, nx.MultiDiGraph)
        assert graph.number_of_edges("human:one", "role:one") == 2
        result = engine.render(data)
        assert result["metrics"] == {
            "total_nodes": 8, "total_edges": 8, "weakly_connected_components": 2,
            "nodes_by_type": dict(human=1, machine=1, client=2, role=2, group=2),
            "edges_by_relationship": dict.fromkeys(projection.EVIDENCE, 1),
        }
        human = next(n for n in result["nodes"] if n["id"] == "human:one")
        assert (human["degree"], human["in_degree"], human["out_degree"]) == (3, 0, 3)
        assert all(e["evidence"] == projection.EVIDENCE[e["relationship"]] for e in result["edges"])
        data.nodes = dict(reversed(list(data.nodes.items())))
        assert engine.render(data) == result


def test_json(client):
    pytest.importorskip("networkx")
    result = client.get(PATH)
    assert result.status_code == 200
    assert result.content == client.get(PATH, params={"snapshot_id": str(SID)}).content
    assert result.json()["snapshot"]["organization_id"] == str(ORG)
    assert "private@" not in result.text
    assert len({e["id"] for e in result.json()["edges"]}) == 8
    empty = client.get(PATH, params={"snapshot_id": str(OLD)}).json()
    assert empty["metrics"]["weakly_connected_components"] == 0
    assert empty["nodes"] == empty["edges"] == []
