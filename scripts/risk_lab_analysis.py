"""Disposable SQLite publication and acceptance checks for the R004 lab."""
import sys
from copy import deepcopy
from uuid import uuid4

from sqlalchemy import create_engine, insert, select
from sqlalchemy.orm import Session

from app.core.database import Base
from app.modules.organizations.models import Organization
from app.modules.identities import models as m
from app.modules.identities.inventory import collect
from app.modules.identities.sync import signatures
from app.modules.graph_analysis.projection import load
from app.modules.risk_analysis.engine import assess
from app.modules.simulation.engine import Scenario
from app.modules.simulation.schemas import Change

LAB = "accesstwin-risk-lab"
API = "accesstwin-api"
USER = "alex.reviewer"
ADMIN, AUDITOR = "organization-admin", "auditor"


class LabFailure(Exception):
    pass


def require(condition, check):
    if not condition:
        raise LabFailure(check)


def inventory_signature(graph):
    rows = {model: signatures(items) for model, items in graph.items()}
    require(all(len(rows[model]) == len(items) for model, items in graph.items()), "A07 duplicates")
    return rows


def publish(session, scope, graph):
    # One new private database and one writer. No PostgreSQL advisory lock or history.
    require(session.get_bind().url.database == ":memory:", "A20 database")
    org = scope["organization_id"]
    session.execute(insert(Organization.__table__), dict(id=org, keycloak_realm=LAB,
                    slug=LAB, name="AccessTwin Risk Lab"))
    machines = sum(row["service_client_id"] is not None for row in graph[m.Identity])
    session.execute(insert(m.Snapshot.__table__), dict(scope, humans=len(graph[m.Identity])-machines,
                    services=machines, groups=len(graph[m.Group]), clients=len(graph[m.Client]),
                    roles=len(graph[m.Role])))
    for model, rows in graph.items():
        if rows:
            session.execute(insert(model.__table__), [{**scope, **row} for row in rows])


def stored(session, graph):
    return {model: frozenset(session.execute(select(model.__table__)).tuples().all())
            for model in [Organization, m.Snapshot, *graph]}


def identify(graph, uid):
    require(len([u for u in graph[m.Identity] if u["id"] == uid and u["enabled"]
                 and u["service_client_id"] is None]) == 1, "A03 enabled Alex")
    clients = [c["id"] for c in graph[m.Client] if c["name"] == API]
    require(len(clients) == 1, "A04 API owner")
    keys = []
    for name in (ADMIN, AUDITOR):
        ids = [r["id"] for r in graph[m.Role] if r["client_id"] == clients[0] and r["name"] == name]
        require(len(ids) == 1, "A04 client roles")
        keys.append("role:" + ids[0])
    return "human:" + uid, *keys


def evaluate(data, user, admin, auditor):
    remove, unsafe = [Change(source=user, target=role, relationship="direct_role")
                      for role in (admin, auditor)]
    require({remove.edge, unsafe.edge} <= data.edges, "A05 direct assignments")
    require(all((user, role, "inherited_role") not in data.edges for role in (admin, auditor)),
            "A06 alternate path")
    baseline = assess(data)
    matches = [f for f in baseline.findings if f.identity_id == user and f.rule_id == "R004"]
    require(len(matches) == 1 and matches[0].severity == "high"
            and {r.role_id for r in matches[0].evidence.roles} == {admin, auditor}, "A09 R004")
    finding = matches[0]
    scenario = Scenario(data, {user: [auditor]})
    good = scenario.simulate([remove]).result
    bad = scenario.simulate([unsafe]).result
    require(finding in good.resolved and not good.introduced and good.affected[0].removed == [admin],
            "A10 admin removal")
    require(good.safety == "declared_access_preserved" and auditor in good.affected[0].preserved
            and good.affected[0].required_lost == [], "A11 auditor preserved")
    require(finding in bad.resolved and bad.safety == "required_access_lost"
            and bad.affected[0].required_lost == [auditor] and admin in bad.affected[0].preserved,
            "A12 unsafe auditor removal")
    result = scenario.recommend(user)
    require(result.recommendations and not result.search_truncated, "A13 nonempty")
    require(len(result.recommendations) == 1 and result.recommendations[0].changes == [remove]
            and result.evaluated == 3 and result.eligible_edges == 2 and result.rejected_required == 2,
            "A14 candidate selection")
    best = result.recommendations[0]
    require(best.safety == "declared_access_preserved" and auditor in best.affected[0].preserved
            and not result.safety_unknown, "A15 required access")
    require(not best.introduced and finding in best.resolved, "A16 no new findings")
    unknown = Scenario(data, {})
    missing = unknown.recommend(user)
    require(unknown.simulate([remove]).result.safety == "unknown" and missing.safety_unknown
            and missing.rejected_unknown == missing.evaluated == 3 and not missing.recommendations,
            "Missing requirements must fail closed")
    return baseline, dict(policy=baseline.policy_version, finding=str(finding.finding_id),
                          rule=finding.rule_id, severity=finding.severity, user=USER,
                          required=AUDITOR, recommended_removal=data.resource_names[best.changes[0].target],
                          safety=good.safety, removing_auditor=bad.safety, evaluated=result.evaluated,
                          rejected_required=result.rejected_required, accepted=len(result.recommendations),
                          undeclared_rejected=missing.rejected_unknown)


def demonstrate(collector, uid):
    graph = collect(collector)
    original = inventory_signature(graph)
    require(original == inventory_signature(collect(collector)), "A07 repeat inventory")
    keys = identify(graph, uid)
    scope = dict(organization_id=uuid4(), snapshot_id=uuid4())
    engine = create_engine("sqlite:///:memory:", hide_parameters=True)
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("PRAGMA temp_store=MEMORY")
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            Base.metadata.create_all(conn)
        with Session(engine) as session, session.begin():
            publish(session, scope, graph)
        with Session(engine) as session:
            before = stored(session, graph)
            data = load(session, *scope.values())
            require(data and data.snapshot.organization_id == scope["organization_id"]
                    and data.snapshot.snapshot_id == scope["snapshot_id"], "A08 published scope")
            for model, rows in original.items():
                actual = session.execute(select(model.__table__)).mappings()
                require(signatures([{k: v for k, v in row.items() if k not in scope}
                                    for row in actual]) == rows, "A08 inventory fidelity")
            prior = deepcopy((data.nodes, data.edges, data.resource_names))
            baseline, report = evaluate(data, *keys)
            require((data.nodes, data.edges, data.resource_names) == prior, "A17 graph changed")
        with Session(engine) as session:
            require(stored(session, graph) == before and assess(load(session, *scope.values())) == baseline,
                    "A17 published snapshot changed")
        require(original == inventory_signature(collect(collector)), "A18 Keycloak changed")
        require(not any(name.startswith(("sklearn", "app.modules.ml_", "app.modules.risk_analysis.hybrid"))
                        for name in sys.modules), "A19 ML loaded")
        return report
    finally:
        engine.dispose()
