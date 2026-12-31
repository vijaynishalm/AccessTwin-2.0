"""Synthetic, in-memory Task 014 fixtures. No provider or external database."""
from datetime import datetime, timezone
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, insert, update
from sqlalchemy.pool import StaticPool

from app.api.v1.router import router
from app.core.database import Base, Database
from app.modules.authentication.authorization import Access, Permission, effective_access
from app.modules.graph_analysis.projection import load
from app.modules.identities import models as m
from app.modules.organizations.models import Organization
from app.modules.risk_analysis.engine import assess
from app.modules.risk_analysis.policy import ADMIN, AUDITOR, Approval, Policy, RoleRef, Rule

ORG, OTHER, SID, OLD, FOREIGN = (UUID(int=i) for i in range(1, 6))
PATH = f"/api/v1/organizations/{ORG}/risks"


def seed(session, org, sid, day, populated=False):
    def add(model, **values):
        session.execute(insert(model.__table__), dict(organization_id=org, snapshot_id=sid, **values))

    clients = {"api": "accesstwin-api", "mgmt": "realm-management", "sync": "accesstwin-sync",
               "app": "other-app", "bot": "worker"}
    roles = {
        "admin": ("api", "organization-admin"), "audit": ("api", "auditor"),
        "manage": ("mgmt", "manage-users"), "same": ("app", "organization-admin"),
        "realm": (None, "organization-admin"), "benign": (None, "manager-admin-helper"),
        "read": ("mgmt", "view-users"), "view": ("mgmt", "view-clients"),
        "query": ("mgmt", "view-realm"),
        **{f"basic{i}": (None, f"basic{i}") for i in range(16)},
    }
    humans = ["safe", "excess", "off", "conflict", "many", "boundary"]
    n = int(populated)
    add(m.Snapshot, published_at=datetime(2026, 1, day, tzinfo=timezone.utc), groups=0,
        clients=len(clients)*n, roles=len(roles)*n, humans=len(humans)*n, services=2*n)
    if not populated:
        return
    for key, name in clients.items():
        add(m.Client, id=key, name=name)
    for key, (client, name) in roles.items():
        add(m.Role, id=key, client_id=client, name=name)
    for key in humans + ["sync", "bot"]:
        add(m.Identity, id=key, enabled=key != "off", display_label="private-label",
            service_client_id=None if key in humans else key)

    def grant(identity, role, direct=True, inherited=False):
        add(m.IdentityRole, identity_id=identity, role_id=role, direct=direct, inherited=inherited)

    for key in ("same", "realm", "benign", "audit"):
        grant("safe", key)
    for key in ("read", "view", "query"):
        grant("sync", key)
    grant("excess", "admin", inherited=True)
    grant("excess", "manage", direct=False, inherited=True)
    grant("bot", "manage", direct=False, inherited=True)
    grant("off", "admin", inherited=True)
    grant("conflict", "admin")
    grant("conflict", "audit", direct=False, inherited=True)
    for i in range(16):
        grant("many", f"basic{i}", inherited=True)
        if i < 15:
            grant("boundary", f"basic{i}", inherited=True)


@pytest.fixture
def db():
    engine = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    database = Database(engine)
    with database.sessions.begin() as session:
        for org, name in [(ORG, "local"), (OTHER, "foreign")]:
            session.add(Organization(id=org, name=name, slug=name, keycloak_realm=name))
        session.flush()
        seed(session, ORG, SID, 2, True)
        seed(session, ORG, OLD, 1)
        seed(session, OTHER, SID, 3)
        seed(session, OTHER, FOREIGN, 4, True)
    yield database
    engine.dispose()


@pytest.fixture
def data(db):
    with db.sessions() as session:
        return load(session, ORG)


@pytest.fixture
def client(db):
    app = FastAPI()
    app.include_router(router)
    app.state.database = db
    app.dependency_overrides[effective_access] = lambda: Access(
        organization_id=ORG, permissions=(Permission.VIEW_RISKS,))
    with TestClient(app) as http:
        yield http


def test_all_rules_and_safe_identities(data):
    result = assess(data)
    assert result.evaluated_rules == list(Rule)
    assert result.severity_counts == {"high": 3, "medium": 2, "low": 0}
    assert {(f.identity_id, f.rule_id) for f in result.findings} == {
        ("human:excess", "R001"), ("machine:bot", "R002"), ("human:off", "R003"),
        ("human:conflict", "R004"), ("human:many", "R005")}
    assert len({f.finding_id for f in result.findings}) == len(result.findings) == 5
    for f in result.findings:
        assert f.organization_id == ORG and f.snapshot_id == SID
        assert f.policy_version == result.policy_version
        assert f.recommended_action and f.explanation
    assert "private-label" not in result.model_dump_json()


def test_assignment_evidence(data):
    findings = {f.rule_id: f for f in assess(data).findings}
    grants = findings["R001"].evidence
    assert (grants.count, grants.limit) == (2, 1)
    assert [(r.role_id, r.client, r.direct, r.inherited) for r in grants.roles] == [
        ("role:admin", "accesstwin-api", True, True),
        ("role:manage", "realm-management", False, True)]
    assert findings["R002"].evidence.service_client_id == "client:bot"
    assert findings["R002"].identity_type == "machine"
    assert not findings["R003"].evidence.enabled
    assert "latent" in findings["R003"].explanation
    assert [r.name for r in findings["R004"].evidence.roles] == ["organization-admin", "auditor"]
    volume = findings["R005"].evidence
    assert (volume.count, volume.limit) == (16, 15)
    assert len({r.role_id for r in volume.roles}) == 16


def test_thresholds_exclusions_and_disabled_rules(data):
    policy = Policy(version="test", max_unapproved_privileged=2,
                    volume_exclusions=frozenset({RoleRef(name="basic0")}),
                    enabled=frozenset({Rule.PRIVILEGED, Rule.VOLUME}))
    assert assess(data, policy).findings == []
    policy = Policy(max_effective_roles=14, enabled=frozenset({Rule.VOLUME}))
    assert {f.identity_id for f in assess(data, policy).findings} == {"human:many", "human:boundary"}


def test_scoped_approvals(data):
    def approved(org, key, role):
        return Approval(organization_id=org, identity_id=key, role=role)

    manage = RoleRef(client="realm-management", name="manage-users")
    policy = Policy(approvals=frozenset({
        approved(OTHER, "machine:bot", manage), approved(ORG, "human:excess", manage),
        approved(ORG, "human:conflict", ADMIN), approved(ORG, "human:off", ADMIN)}))
    findings = {f.rule_id: f for f in assess(data, policy).findings}
    assert set(findings) == {"R002", "R003", "R004", "R005"}
    assert findings["R003"].evidence.roles[0].privilege_status == "approved"
    assert findings["R004"].evidence.roles[0].privilege_status == "approved"
    policy = Policy(approvals=frozenset({approved(ORG, "machine:bot", manage)}))
    assert all(f.rule_id != "R002" for f in assess(data, policy).findings)


def test_exact_realm_scope_and_no_blanket_sync_exemption(data):
    policy = Policy(privileged=frozenset({RoleRef(name="organization-admin")}),
                    max_unapproved_privileged=0, enabled=frozenset({Rule.PRIVILEGED}))
    finding, = assess(data, policy).findings
    assert finding.identity_id == "human:safe"
    assert finding.evidence.roles[0].scope == "realm"
    data.edge("machine:sync", "role:manage", "direct_role")
    assert any(f.identity_id == "machine:sync" and f.rule_id == "R002"
               for f in assess(data).findings)


def test_conflicts_and_determinism(data):
    policy = Policy(conflicts=((ADMIN, AUDITOR), (ADMIN, RoleRef(client="realm-management",
                                                               name="manage-users"))))
    before = assess(data, policy)
    assert sum(f.rule_id == "R004" for f in before.findings) == 2
    data.nodes = dict(reversed(list(data.nodes.items())))
    assert assess(data, policy).model_dump_json() == before.model_dump_json()
    assert assess(data, Policy(version="changed")).findings[0].finding_id != before.findings[0].finding_id


def test_no_assignment_inference(data):
    data.edge("role:read", "role:manage", "composite_role")
    assert all(f.identity_id != "machine:sync" for f in assess(data).findings)


def test_redacted_label_cannot_be_a_policy_key(db):
    with db.sessions.begin() as session:
        session.get(m.Role, (ORG, SID, "benign")).name = "hidden@example.invalid"
        data = load(session, ORG)
        assert data.nodes["role:benign"]["label"] == "role:benign"
        policy = Policy(privileged=frozenset({RoleRef(name="role:benign")}),
                        max_unapproved_privileged=0, enabled=frozenset({Rule.PRIVILEGED}))
        assert assess(data, policy).findings == []
        result = assess(data, Policy(max_effective_roles=0))
        assert "hidden@example.invalid" not in result.model_dump_json()


@pytest.mark.parametrize("kwargs", [
    {"max_unapproved_privileged": -1}, {"max_effective_roles": True},
    {"conflicts": ((ADMIN, AUDITOR), (AUDITOR, ADMIN))}, {"conflicts": ((ADMIN, ADMIN),)},
    {"severities": ()},
])
def test_policy_validation(kwargs):
    with pytest.raises(ValueError):
        Policy(**kwargs)


def test_api_history_and_isolation(client, db):
    result = client.get(PATH)
    assert result.status_code == 200
    assert result.content == client.get(PATH, params={"snapshot_id": str(SID)}).content
    assert result.json()["severity_counts"]["high"] == 3
    assert client.get(PATH, params={"snapshot_id": str(OLD)}).json()["findings"] == []
    assert client.get(PATH, params={"snapshot_id": str(FOREIGN)}).status_code == 404
    assert client.get(PATH, params={"snapshot_id": "bad"}).status_code == 422
    assert client.get(PATH.replace(str(ORG), str(OTHER))).status_code == 403
    assert client.post(PATH).status_code == 405
    with db.sessions() as session:
        assert assess(load(session, OTHER, SID)).findings == []
    client.app.dependency_overrides[effective_access] = lambda: Access(
        organization_id=ORG, permissions=(Permission.VIEW_IDENTITIES,))
    assert client.get(PATH).status_code == 403


def test_ambiguous_role_rejected(client, db):
    with db.sessions.begin() as session:
        session.execute(update(m.Role).where(m.Role.organization_id == ORG,
                                             m.Role.id == "benign").values(name="organization-admin"))
    response = client.get(PATH)
    assert response.status_code == 409
    assert "organization-admin" not in response.text


HYBRID = PATH + "/hybrid"


def test_hybrid_scope_and_fallback(client):
    result = client.get(HYBRID).json()
    assert result["rules"] == client.get(PATH).json()
    assert result["model_status"] == "disabled"
    assert result["insufficient_data"] and result["outside_synthetic_size_range"]
    assert all(i["advisory_review"] is None for i in result["identities"])
    old = client.get(HYBRID, params={"snapshot_id": str(OLD)}).json()
    assert old["identities"] == [] and old["insufficient_data"]
    assert client.get(HYBRID, params={"snapshot_id": str(FOREIGN)}).status_code == 404
    assert client.get(HYBRID.replace(str(ORG), str(OTHER))).status_code == 403
    assert client.post(HYBRID).status_code == 405
    client.app.dependency_overrides[effective_access] = lambda: Access(
        organization_id=ORG, permissions=(Permission.VIEW_IDENTITIES,))
    assert client.get(HYBRID).status_code == 403


def test_bad_selection(client, monkeypatch):
    from app.modules.risk_analysis import hybrid
    monkeypatch.setattr(hybrid, "SELECTION", type("Bad", (), {"read_bytes": lambda self: b"{}"})())
    client.app.state.hybrid = hybrid.initialize()
    result = client.get(HYBRID).json()
    assert result["model_status"] == "initialization_failed"
    assert result["rules"] == client.get(PATH).json()


def test_frozen_hybrid(client, data, monkeypatch):
    from app.modules.risk_analysis import hybrid
    from app.modules.ml_anomaly import models
    from app.modules.ml_anomaly.data import Dataset
    if not hybrid.SELECTION.exists():
        pytest.skip("Local Task 016 selection required")
    partition = Dataset.partition

    def train_only(self, split):
        assert split == "train"
        return partition(self, split)

    monkeypatch.setattr(Dataset, "partition", train_only)
    client.app.state.hybrid = hybrid.initialize()
    monkeypatch.setattr(models, "fit_candidate", lambda *args: pytest.fail("request fit"))
    response = client.get(HYBRID)
    assert response.content == client.get(HYBRID).content
    result = response.json()
    assert result["model_status"] == "available" and result["experimental"]
    assert result["rules"] == client.get(PATH).json()
    assert {i["identity_id"]: i["features"] for i in result["identities"]} == hybrid.extract(data)
    for item in result["identities"]:
        flags = []
        for name in ("isolation_forest", "lof"):
            signal = item[name]
            assert signal["flagged"] == (signal["score"] >= signal["threshold"])
            flags.append(signal["flagged"])
        assert item["agreement"] == ["neither_flagged", "split", "both_flagged"][sum(flags)]
        assert item["advisory_review"] == any(flags)
    monkeypatch.setattr(models.Detector, "score", lambda *args: ([], 0))
    failed = client.get(HYBRID).json()
    assert failed["model_status"] == "inference_failed"
    assert failed["rules"] == result["rules"]
    assert all(i["lof"] is None for i in failed["identities"])
