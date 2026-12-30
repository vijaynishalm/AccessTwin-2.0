"""Offline graph accuracy, paired interventions and export isolation."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import io
import json
import math
from uuid import UUID

import pytest

from app.modules.graph_analysis.projection import Projection
from app.modules.identities import models as m
from app.modules.ml_features.export import artifacts
from app.modules.ml_features.features import COLUMNS, extract
from app.modules.ml_features.synthetic import Config, SCENARIOS, generate, plan


def test_graph_evidence_and_leave_one_out_statistics():
    graph = Projection(m.Snapshot(organization_id=UUID(int=1), snapshot_id=UUID(int=2)))
    app = graph.node("client", m.Client(id="app"), "realm-management")
    bot_client = graph.node("client", m.Client(id="bot"), "bot")
    admin = graph.node("role", m.Role(id="manage"), "manage-users")
    other = graph.node("role", m.Role(id="same"), "manage-users")
    view = graph.node("role", m.Role(id="view"), "view-users")
    graph.edge(app, admin, "owns_role")
    graph.edge(app, view, "owns_role")
    group = graph.node("group", m.Group(id="unit"), "unit")
    root = graph.node("group", m.Group(id="root"), "root")
    graph.edge(group, root, "parent_group")
    human = graph.node("human", m.Identity(id="a"), None, enabled=True)
    peer = graph.node("human", m.Identity(id="b"), None, enabled=True)
    bot = graph.node("machine", m.Identity(id="c"), None, enabled=False)
    graph.edge(bot, bot_client, "service_account_of")
    for identity in (human, peer):
        graph.edge(identity, group, "member_of")
        graph.edge(identity, other, "direct_role")
    graph.edge(human, admin, "direct_role")
    graph.edge(human, admin, "inherited_role")
    graph.edge(human, view, "inherited_role")
    rows = extract(graph)
    assert rows[human] == dict(
        is_machine=0, enabled=1, effective_role_count=3, direct_role_count=2,
        inherited_role_count=2, privileged_role_count=1, group_membership_count=1,
        accessible_client_count=1, in_degree=0, out_degree=5, degree=5,
        peer_role_count_z=2.0, peer_client_count_z=1.0, peer_role_rarity=0.666667)
    assert rows[peer]["privileged_role_count"] == 0
    assert rows[peer]["peer_role_count_z"] == -2
    assert rows[bot]["is_machine"] == 1 and rows[bot]["enabled"] == 0
    assert rows[bot]["accessible_client_count"] == rows[bot]["peer_role_rarity"] == 0


@pytest.fixture(scope="module")
def files():
    return artifacts(Config())


def parse_csv(files, name):
    return list(csv.DictReader(io.StringIO(files[name].decode())))


def test_reproducible_files_and_manifest(files):
    assert artifacts(Config()) == files
    changed = artifacts(Config(seed=33, families=7, records=560))
    alternate = artifacts(Config(seed=34, families=7, records=560))
    assert changed["features.csv"] != alternate["features.csv"]
    manifest = json.loads(files["manifest.json"])
    assert manifest["sha256"] == {name: sha256(data).hexdigest()
                                  for name, data in files.items() if name != "manifest.json"}


def test_split_isolation_and_alignment(files):
    assignments = parse_csv(files, "splits.csv")
    truth = [json.loads(line) for line in files["scenarios.jsonl"].splitlines()]
    assert len(assignments) == len(truth) == len(parse_csv(files, "features.csv")) == 2000
    assert Counter(a["split"] for a in assignments) == dict(train=1400, validation=300, test=300)
    tenants, bases = defaultdict(set), defaultdict(set)
    ids = set()
    for index, (assignment, target) in enumerate(zip(assignments, truth, strict=True)):
        assert index == int(assignment["row_index"]) == target["row_index"]
        org = assignment["organization_id"]
        tenants[org].add(assignment["split"])
        bases[assignment["base_scenario_id"]].add(assignment["split"])
        ids.add((org, target["identity_id"]))
    assert len(tenants) == 40 and len(bases) == 20 and len(ids) == 2000
    assert all(len(splits) == 1 for splits in [*tenants.values(), *bases.values()])
    stats = json.loads(files["statistics.json"])
    for split in ("train", "validation", "test"):
        selected = [t for a, t in zip(assignments, truth) if a["split"] == split]
        distribution = Counter(t["scenario"] for t in selected)
        assert set(distribution) == set(SCENARIOS) | {"normal"}
        assert stats[split]["scenarios"] == distribution
        assert stats[split]["anomalous"] == sum(t["label"] for t in selected)


def test_feature_allowlist_and_ranges(files):
    schema = json.loads(files["schema.json"])
    assert [col["name"] for col in schema["model_inputs"]] == list(COLUMNS)
    for raw in parse_csv(files, "features.csv"):
        assert list(raw) == list(COLUMNS)
        assert not (set(raw) & {"label", "scenario", "row_index", "identity_id", "organization_id",
                                "department", "split", "base_scenario_id", "rule_id", "finding_id"})
        row = {k: float(v) for k, v in raw.items()}
        assert all(math.isfinite(x) for x in row.values())
        for key, (kind, _) in COLUMNS.items():
            if kind == "binary":
                assert row[key] in (0, 1)
            elif kind == "integer":
                assert row[key].is_integer() and row[key] >= 0
        effective = row["effective_role_count"]
        assert max(row["direct_role_count"], row["inherited_role_count"]) <= effective
        assert effective <= row["direct_role_count"] + row["inherited_role_count"]
        assert row["privileged_role_count"] <= effective
        assert row["accessible_client_count"] <= effective
        assert row["degree"] == row["in_degree"] + row["out_degree"]
        assert 0 <= row["peer_role_rarity"] <= 1


def test_interventions_against_unmodified_baselines(files):
    # Generate counterfactual controls in memory only. No paired controls in the export.
    truth = [json.loads(line) for line in files["scenarios.jsonl"].splitlines()]
    scopes = parse_csv(files, "splits.csv")
    matrix = parse_csv(files, "features.csv")
    lookup = {(s["organization_id"], t["identity_id"]): (t, x)
              for s, t, x in zip(scopes, truth, matrix, strict=True)}
    legit = set()
    config = Config()
    for tenant in plan(config):
        base, control = generate(tenant, 0.0)
        graph, labels = generate(tenant, config.anomaly_rate)
        assert all(t["label"] == 0 for t in control.values())
        assert base.nodes == graph.nodes
        assert base.edges <= graph.edges
        added = defaultdict(set)
        for source, role, relation in graph.edges - base.edges:
            if relation == "direct_role":
                added[source].add(role)
        rows = extract(graph)
        for key, info in labels.items():
            target, raw = lookup[str(graph.snapshot.organization_id), key]
            assert all(target[k] == v for k, v in info.items())
            assert rows[key] == {k: float(v) for k, v in raw.items()}
            assert sorted(added[key]) == info["injected_direct_roles"]
            assert info["label"] == int(bool(added[key])) == int(info["scenario"] != "normal")
            if info["legitimate_admin_roles"]:
                legit.add(graph.nodes[key]["type"])
                assert rows[key]["privileged_role_count"] >= 1 and info["label"] == 0
            scenario = info["scenario"]
            if scenario == "machine_admin":
                assert rows[key]["is_machine"] and rows[key]["privileged_role_count"] == 1
            elif scenario == "excess_privilege":
                assert rows[key]["privileged_role_count"] == 3
            elif scenario == "unusual_combination":
                assert all((key, "role:" + role, "direct_role") in graph.edges
                           for role in ("submit", "approve"))
            elif scenario == "peer_outlier":
                for role in added[key]:
                    department = role.removesuffix("-edit").removeprefix("role:")
                    assert (key, "group:" + department, "member_of") not in graph.edges
        labels.clear()
        assert extract(graph) == rows
    assert legit == {"human", "machine"}


@pytest.mark.parametrize("args", [{"families": 1}, {"records": 20}, {"anomaly_rate": 0.9}])
def test_invalid_settings(args):
    with pytest.raises(ValueError):
        Config(**args)
