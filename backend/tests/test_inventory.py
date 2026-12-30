"""Offline only. Synthetic HTTP responses and in-memory DDL."""
from importlib import import_module
import json
import time
from unittest.mock import MagicMock, PropertyMock
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
import sqlalchemy as sa
from sqlalchemy.pool import StaticPool

from app.core.database import Database
from app.modules.authentication.authorization import Access, Permission, effective_access
from app.modules.identities import api, connector, models as m, sync
from app.modules.identities.connector import Keycloak, SyncError
from app.modules.identities.inventory import collect
from app.modules.organizations.models import Organization

ORG, OTHER = uuid4(), uuid4()


class Source(Keycloak):
    def __init__(self):
        self.data = {
            "/users": [dict(id="human", enabled=True, username="demo.user", email="PRIVATE",
                            firstName="PRIVATE", lastName="PRIVATE", phone="PRIVATE")],
            "/users/count": 1,
            "/clients": [dict(id="client", clientId="accesstwin-sync",
                              serviceAccountsEnabled=True, secret="PRIVATE")],
            "/clients/client/service-account-user": dict(id="bot", enabled=True, username="PRIVATE"),
            "/roles": [dict(id="parent", name="Parent", clientRole=False, composite=True)],
            "/clients/client/roles": [dict(id="child", name="Child", clientRole=True,
                                           containerId="client", composite=False)],
            "/roles-by-id/parent/composites": [dict(id="child")],
            "/groups": [dict(id="g", name="Parent")],
            "/groups/g/children": [dict(id="nested", name="Team")],
            "/groups/nested/children": [],
            "/groups/count": dict(count=2),
            "/groups/g/role-mappings": dict(realmMappings=[dict(id="parent")]),
            "/groups/nested/role-mappings": {},
            "/users/human/groups": [dict(id="nested")],
            "/users/bot/groups": [],
            "/users/human/role-mappings": dict(clientMappings={
                "app": dict(id="client", mappings=[dict(id="child")])}),
            "/users/bot/role-mappings": dict(realmMappings=[dict(id="parent")]),
        }

    def get(self, path, **query):
        rows = self.data[path]
        if "first" in query:
            start = query["first"]
            return rows[start:start + 1]  # server caps each page at one
        return rows


def test_projection_and_graph():
    graph = collect(Source())
    assert "PRIVATE" not in repr(graph)
    assert graph[m.Identity][1]["service_client_id"] == "client"
    assert graph[m.Membership] == [dict(identity_id="human", group_id="nested")]
    assert graph[m.Composite] == [dict(role_id="parent", child_id="child")]
    assert {(r["identity_id"], r["role_id"], r["direct"], r["inherited"])
            for r in graph[m.IdentityRole]} == {
                ("human", "child", True, True), ("human", "parent", False, True),
                ("bot", "parent", True, False), ("bot", "child", False, True)}


def test_labels(monkeypatch):
    source = Source()
    assert collect(source)[m.Identity][0]["display_label"] == "human"
    graph = collect(source, demo_usernames=True)
    assert "PRIVATE" not in repr(graph)
    assert [u["display_label"] for u in graph[m.Identity]] == ["demo.user", "accesstwin-sync"]
    monkeypatch.setattr("app.modules.identities.inventory.REALM", "other")
    assert collect(source, demo_usernames=True)[m.Identity][0]["display_label"] == "human"


@pytest.mark.parametrize("value", [None, "demo@example.invalid", "Demo User", "1234567890",
                                   "+15551234567", "x" * 256, "demo\nuser", {}])
def test_unsafe_username_fallback(value):
    source = Source()
    source.data["/users"][0]["username"] = value
    assert collect(source, demo_usernames=True)[m.Identity][0]["display_label"] == "human"


def test_label_changes_are_not_removals(db):
    source = Source()
    for name in ("demo.user", "renamed.user"):
        source.data["/users"][0]["username"] = name
        with db.sessions.begin() as session:
            sync.synchronize(session, ORG, source, demo_usernames=True)
    with db.sessions.begin() as session:
        sync.synchronize(session, ORG, source)
        labels = session.scalars(sa.select(m.Identity.display_label).where(m.Identity.id == "human"))
        assert set(labels) == {"human", "demo.user", "renamed.user"}


def test_pagination_and_duplicates():
    source = Source()
    source.data["/users"].append(dict(id="second"))
    assert len(list(source.pages("/users"))) == 2
    source.data["/users"].append(dict(id="human"))
    with pytest.raises(SyncError):
        list(source.pages("/users"))


@pytest.mark.parametrize("path,value", [
    ("/users/count", 2), ("/groups/count", {"count": 3}),
    ("/roles-by-id/parent/composites", []),
    ("/roles-by-id/parent/composites", [{"id": "parent"}]),
    ("/users/bot/groups", [{"id": "foreign"}]),
    ("/clients/client/service-account-user", {"id": "human"}),
    ("/users", [{"id": "../escape"}]),
])
def test_incomplete(path, value):
    source = Source()
    source.data[path] = value
    with pytest.raises(SyncError):
        collect(source)


def test_transport(monkeypatch, capsys):
    factory = MagicMock()
    monkeypatch.setattr(connector.http.client, "HTTPConnection", factory)
    monkeypatch.setattr(connector.time, "sleep", lambda _: None)
    response = factory.return_value.getresponse.return_value.__enter__.return_value
    response.headers.get_content_type.return_value = "application/json"
    response.length = 0
    type(response).status = PropertyMock(
        side_effect=[200, 200, 503, 401, 200, 200, 403])
    monkeypatch.setattr(Keycloak, "_validate", lambda *_: None)
    response.read.return_value = b'{"access_token":"PRIVATE-token"}'
    with pytest.raises(SyncError, match="403") as error:
        Keycloak("PRIVATE-secret").get("/users")
    calls = factory.return_value.request.call_args_list
    assert [c.args[0] for c in calls] == ["POST", "GET", "GET", "GET", "POST", "GET", "GET"]
    assert all("/realms/accesstwin-demo-tech/" in c.args[1] for c in calls)
    assert "PRIVATE" not in str(error.value) + str(capsys.readouterr())


def test_read_only_token():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    keys = {"keys": [dict(public, kid="test", alg="RS256", use="sig")]}
    roles = sorted(connector.REQUIRED | connector.IMPLIED)
    claims = dict(iss=f"http://localhost:8080/realms/{connector.REALM}", sub="bot",
                  azp=connector.CLIENT, aud="realm-management", typ="Bearer",
                  exp=int(time.time()) + 60, iat=int(time.time()),
                  resource_access={"realm-management": {"roles": roles}})

    def validate():
        token = jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test"})
        Keycloak._validate(token, keys)

    validate()
    roles.append("realm-admin")
    with pytest.raises(SyncError):
        validate()
    roles.clear()
    with pytest.raises(SyncError):
        validate()
    with pytest.raises(SyncError):
        Keycloak("synthetic").get("/clients/example/client-secret")


@pytest.fixture
def db(monkeypatch):
    engine = sa.create_engine("sqlite://", poolclass=StaticPool,
                              connect_args={"check_same_thread": False})
    migration = import_module("migrations.versions.0002_identity_snapshots")
    with engine.begin() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")
        Organization.__table__.create(conn)
        monkeypatch.setattr(migration, "op", Operations(MigrationContext.configure(conn)))
        migration.upgrade()
        for key, name in [(ORG, connector.REALM), (OTHER, "other")]:
            conn.execute(sa.insert(Organization), dict(id=key, keycloak_realm=name,
                                                      name=name, slug=name))
    monkeypatch.setattr(sync, "lock", lambda *_: None)
    yield Database(engine)
    with engine.begin() as conn:
        migration.op = Operations(MigrationContext.configure(conn))
        migration.downgrade()
        assert sa.inspect(conn).get_table_names() == ["organizations"]
    engine.dispose()


def test_busy():
    session = MagicMock()
    session.scalar.return_value = False
    with pytest.raises(SyncError, match="already running"):
        sync.synchronize(session, ORG, Source())


def test_changed_second_pass(db):
    source = Source()
    original = source.get

    def changing(path, **query):
        if path == "/users/bot/groups":
            source.data["/users"][0]["enabled"] = False
        return original(path, **query)

    source.get = changing
    with pytest.raises(SyncError, match="Inconsistent"), db.sessions.begin() as session:
        sync.synchronize(session, ORG, source)
    with db.sessions.begin() as session:
        assert session.scalar(sync.history(ORG)) is None


def test_repeat_and_acknowledge(db):
    source = Source()
    with db.sessions.begin() as session:
        sync.synchronize(session, ORG, source)
        sid = session.scalar(sync.history(ORG)).snapshot_id
    source.data["/users/human/groups"] = []
    with pytest.raises(SyncError, match="Stale"), db.sessions.begin() as session:
        sync.synchronize(session, ORG, source, allow_removals=uuid4())
    with db.sessions.begin() as session:
        sync.synchronize(session, ORG, source, allow_removals=sid)
        assert len(session.scalars(sync.history(ORG)).all()) == 2
        assert session.scalars(sa.select(m.Membership)).one().snapshot_id == sid


def test_atomic(db):
    source = Source()
    with db.sessions.begin() as session:
        sync.synchronize(session, ORG, source, dry_run=True)
        assert session.scalar(sync.history(ORG)) is None
        sync.synchronize(session, ORG, source)
        previous = session.scalar(sync.history(ORG)).snapshot_id
    with pytest.raises(SyncError), db.sessions.begin() as session:
        sync.synchronize(session, OTHER, source)
    source.data["/users/human/groups"] = []
    with pytest.raises(SyncError, match="removals"), db.sessions.begin() as session:
        sync.synchronize(session, ORG, source)
    with db.engine.begin() as conn:
        conn.exec_driver_sql("""CREATE TRIGGER reject_grants BEFORE INSERT ON sync_identity_roles
                                BEGIN SELECT RAISE(ABORT, 'synthetic'); END""")
    with pytest.raises(sa.exc.IntegrityError), db.sessions.begin() as session:
        sync.synchronize(session, ORG, source, allow_removals=previous)
    with db.sessions.begin() as session:
        assert session.scalars(sync.history(ORG)).one().snapshot_id == previous
        assert session.scalar(sa.select(sa.func.count()).select_from(m.Identity)) == 2


def test_cross_scope_constraint(db):
    with db.sessions.begin() as session:
        sync.synchronize(session, ORG, Source())
        sid = session.scalar(sync.history(ORG)).snapshot_id
        session.add(m.Snapshot(organization_id=OTHER, snapshot_id=sid, humans=0, services=0,
                               groups=0, clients=0, roles=0))
    with pytest.raises(sa.exc.IntegrityError), db.sessions.begin() as session:
        session.add(m.Identity(organization_id=OTHER, snapshot_id=sid, id="foreign",
                               enabled=True, service_client_id="client"))


def test_scoped_pages(db):
    app = FastAPI()
    app.include_router(api.router)
    app.state.database = db
    with db.sessions.begin() as session:
        sync.synchronize(session, ORG, Source(), demo_usernames=True)
        foreign = uuid4()
        session.add(m.Snapshot(organization_id=OTHER, snapshot_id=foreign, humans=0,
                               services=0, groups=0, clients=0, roles=0))
    permissions = [Permission.VIEW_IDENTITIES]
    app.dependency_overrides[effective_access] = lambda: Access(
        organization_id=ORG, permissions=tuple(permissions))
    with TestClient(app) as client:
        for resource in ["identities", "groups", "clients", "roles", "sync/status"]:
            path = f"/organizations/{ORG}/{resource}"
            response = client.get(path + "?limit=1")
            assert len(response.json()["items"]) == 1 and str(foreign) not in response.text
            assert client.get(path.replace(str(ORG), str(OTHER))).status_code == 403
            permissions.clear()
            assert client.get(path).status_code == 403
            permissions.append(Permission.VIEW_IDENTITIES)
        path = f"/organizations/{ORG}/identities"
        response = client.get(path)
        assert "PRIVATE" not in response.text
        assert [u["display_label"] for u in response.json()["items"]] == [
            "accesstwin-sync", "demo.user"]
        assert client.get(path + f"?snapshot_id={foreign}").status_code == 404
        assert client.get(path + "?limit=201").status_code == 422
        assert client.get(path + "?offset=1").json()["items"][0]["id"] == "human"
