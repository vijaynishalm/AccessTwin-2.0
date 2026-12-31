"""Synthetic shared bundle scenario using the graph tests' in-memory database."""
from copy import deepcopy

import pytest
from sqlalchemy import insert, update

from test_graph import FOREIGN, OLD, ORG, OTHER, SID, client, db
from app.modules.authentication.authorization import Access, Permission, effective_access
from app.modules.graph_analysis.projection import InvalidSnapshot, load
from app.modules.identities import models as m
from app.modules.simulation.engine import Scenario
from app.modules.simulation.schemas import Change

BASE = f"/api/v1/organizations/{ORG}"
SIM, REC = BASE + "/simulations", BASE + "/recommendations"
USER, BOT = "human:one", "machine:bot"
ADMIN, BUNDLE = "role:one", "role:parent"
DIRECT = dict(source=USER, target=ADMIN, relationship="direct_role")
MEMBER = dict(source=BOT, target="group:one", relationship="member_of")
SHARED = dict(source="group:root", target=BUNDLE, relationship="group_role")
REQUIRED = {USER: [BUNDLE, ADMIN], BOT: []}
GRANTS = (Permission.VIEW_RISKS, Permission.RUN_SIMULATIONS, Permission.RECOMMEND)


def authorize(client, permissions=GRANTS):
    client.app.dependency_overrides[effective_access] = lambda: Access(
        organization_id=ORG, permissions=permissions)


@pytest.fixture
def demo(db, client):
    authorize(client)
    scope = dict(organization_id=ORG, snapshot_id=SID)
    with db.sessions.begin() as session:
        session.execute(update(m.Client).filter_by(**scope, id="one").values(name="accesstwin-api"))
        session.execute(update(m.Role).filter_by(**scope, id="one").values(name="organization-admin"))
        session.execute(insert(m.Membership).values(**scope, identity_id="bot", group_id="one"))
        for key, role in [("one", "parent"), ("bot", "parent"), ("bot", "one")]:
            session.execute(insert(m.IdentityRole).values(
                **scope, identity_id=key, role_id=role, direct=False, inherited=True))
    return client


def test_inheritance_and_immutability(demo, db):
    with db.sessions() as session:
        data = load(session, ORG)
    original = deepcopy(data.edges)
    scenario = Scenario(data, REQUIRED)
    outcome = scenario.simulate([Change(**DIRECT)]).result
    assert outcome.affected[0].removed == []
    assert outcome.affected[0].preserved == [ADMIN, BUNDLE]
    assert not outcome.resolved
    both = scenario.simulate([Change(**DIRECT), Change(**SHARED)]).result
    assert both.affected[0].removed == [ADMIN, BUNDLE]
    assert data.edges == original
    assert scenario.simulate([Change(**DIRECT)]).result == outcome
    with db.sessions() as session:
        assert load(session, ORG).edges == original


def test_shared_impact_and_policy(demo):
    response = demo.post(SIM, json=dict(changes=[SHARED], required=REQUIRED))
    assert response.status_code == 200
    assert "private@example.invalid" not in response.text
    result = response.json()["result"]
    human, machine = result["affected"]
    assert human["preserved"] == [ADMIN] and human["required_lost"] == [BUNDLE]
    assert machine["removed"] == [ADMIN, BUNDLE]
    assert result["safety"] == "required_access_lost"
    assert [f["rule_id"] for f in result["resolved"]] == ["R003"]
    assert not result["introduced"] and result["remaining_count"] == 0


def test_safe_recommendations_and_unknown(demo):
    body = dict(identity_id=BOT, required=REQUIRED)
    response = demo.post(REC, json=body)
    assert response.status_code == 200 and response.content == demo.post(REC, json=body).content
    report = response.json()
    assert report["rejected_required"] >= 1
    assert [r["changes"] for r in report["recommendations"]] == [[MEMBER]]
    for required in [{}, {BOT: [ADMIN]}, {USER: []}]:
        result = demo.post(REC, json=dict(identity_id=BOT, required=required)).json()
        assert result["recommendations"] == []
        assert result["safety_unknown"] or result["rejected_required"]
    unknown = demo.post(SIM, json=dict(changes=[MEMBER])).json()["result"]
    assert unknown["safety"] == "unknown"
    ranked = demo.post(REC, json=dict(identity_id=BOT, required={USER: [], BOT: []})).json()
    assert ranked["recommendations"][0]["changes"] == [MEMBER]
    assert all(len(r["changes"]) == 1 for r in ranked["recommendations"])


def test_two_independent_grants(demo, db):
    with db.sessions() as session:
        data = load(session, ORG)
    data.edge(BOT, ADMIN, "direct_role")
    report = Scenario(data, REQUIRED).recommend(BOT)
    assert len(report.recommendations) == 1
    assert len(report.recommendations[0].changes) == 2
    assert report.recommendations[0].resolved[0].identity_id == BOT


def test_bounded_search_with_redundant_memberships(demo, db):
    with db.sessions() as session:
        data = load(session, ORG)
    for index in range(8):
        key = f"group:branch{index}"
        data.nodes[key] = dict(type="group", label="Branch")
        data.edge(BOT, key, "member_of")
        data.edge(key, "group:root", "parent_group")
    scenario = Scenario(data, REQUIRED)
    single = scenario.simulate([Change(**MEMBER)]).result
    assert single.affected[0].preserved == [ADMIN, BUNDLE]
    report = scenario.recommend(BOT)
    assert report.search_truncated and report.eligible_edges == 10
    assert report.evaluated == 36 and not report.recommendations


def test_abstain(client, db):
    authorize(client)
    # Graph fixture omits the derived bundle, although its child is recorded.
    assert client.post(SIM, json=dict(changes=[DIRECT])).status_code == 409
    assert client.post(REC, json=dict(identity_id=BOT)).status_code == 409
    with db.sessions() as session:
        data = load(session, ORG)
    data.edge(USER, BUNDLE, "inherited_role")
    data.edge(ADMIN, BUNDLE, "composite_role")
    with pytest.raises(InvalidSnapshot):
        Scenario(data, {})


@pytest.mark.parametrize("path,body,permission", [
    (SIM, dict(changes=[MEMBER]), Permission.RUN_SIMULATIONS),
    (REC, dict(identity_id=BOT), Permission.RECOMMEND),
])
def test_scope_and_authorization(demo, path, body, permission):
    assert demo.post(path.replace(str(ORG), str(OTHER)), json=body).status_code == 403
    assert demo.post(path, params={"snapshot_id": str(FOREIGN)}, json=body).status_code == 404
    assert demo.post(path, params={"snapshot_id": str(OLD)}, json=body).status_code == 422
    assert demo.post(path, params={"snapshot_id": str(SID)}, json=body).status_code == 200
    authorize(demo, tuple(p for p in GRANTS if p != permission))
    assert demo.post(path, json=body).status_code == 403
    authorize(demo, (permission,))
    assert demo.post(path, json=body).status_code == 403


def test_invalid_and_oversized_requests(demo):
    for changes in [[], [DIRECT] * 2, [DIRECT] * 9, [dict(DIRECT, relationship="inherited_role")],
                    [dict(DIRECT, target="role:unknown")]]:
        assert demo.post(SIM, json=dict(changes=changes)).status_code == 422
    for required in [{BOT: ["role:missing"]}, {BOT: [ADMIN] * 65}, {"human:missing": []}]:
        assert demo.post(REC, json=dict(identity_id=BOT, required=required)).status_code == 422
