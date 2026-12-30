"""Seeded synthetic IAM organizations. No database session is opened."""
from dataclasses import dataclass
from random import Random
from uuid import NAMESPACE_URL, uuid5

from app.modules.graph_analysis.projection import Projection
from app.modules.identities import models as m
from app.modules.identities.inventory import expand


DEPARTMENTS = ("engineering", "finance", "support", "sales", "operations", "hr", "legal", "security")
SCENARIOS = ("machine_admin", "excess_privilege", "unusual_combination", "peer_outlier")


@dataclass(frozen=True)
class Config:
    seed: int = 15015
    records: int = 2000
    families: int = 20
    anomaly_rate: float = 0.08

    def __post_init__(self):
        if not 7 <= self.families <= 100:
            raise ValueError("Choose 7 to 100 base scenarios")
        if not 80 * self.families <= self.records <= 400 * self.families:
            raise ValueError("Choose 80 to 400 records per base scenario on average")
        if not 0 <= self.anomaly_rate <= 0.25:
            raise ValueError("Anomaly rate must be between 0 and 0.25")


@dataclass(frozen=True)
class Tenant:
    seed: str
    family: str
    split: str
    size: int
    departments: tuple[str, ...]
    editor_rate: float
    machine_rate: float


def plan(config):
    """Partition whole template families before generating or labeling identities."""
    families = list(range(config.families))
    Random(f"{config.seed}:split").shuffle(families)
    holdout = round(config.families * 0.15)
    total, remainder = divmod(config.records, config.families)
    for position, index in enumerate(families):
        split = ("test" if position < holdout else
                 "validation" if position < 2 * holdout else "train")
        family = f"base-{index:03}"
        seed = f"{config.seed}:{family}"
        rng = Random(seed)
        departments = tuple(rng.sample(DEPARTMENTS, rng.randint(3, 6)))
        editors = rng.uniform(0.15, 0.6)
        machines = rng.uniform(0.10, 0.24)
        size = total + int(index < remainder)
        smaller = rng.randint(size * 2 // 5, (size - 1) // 2)
        for variant, count in enumerate((smaller, size - smaller)):
            yield Tenant(f"{seed}:{variant}", family, split, count, departments, editors, machines)


def generate(tenant, anomaly_rate):
    """One organization, one graph and separate intervention records."""
    rng = Random(tenant.seed)
    org = uuid5(NAMESPACE_URL, "accesstwin-synthetic:" + tenant.seed)
    snapshot = m.Snapshot(organization_id=org, snapshot_id=uuid5(org, "snapshot"))
    graph = Projection(snapshot)

    def client(name):
        return graph.node("client", m.Client(id=name), name)

    def role(key, name, owner=None):
        node = graph.node("role", m.Role(id=key), name)
        if owner:
            graph.edge(owner, node, "owns_role")
        return node

    management = client("realm-management")
    admin = [role(name, name, management) for name in ("manage-users", "manage-clients", "manage-realm")]
    billing = client("expenses")
    submit = role("submit", "submit", billing)
    approve = role("approve", "approve", billing)
    common = role("member", "member")
    root = graph.node("group", m.Group(id="staff"), "staff")
    graph.edge(root, common, "group_role")
    groups, reads, edits, composites = {}, {}, {}, {}
    for dept in tenant.departments:
        app = client(dept + "-app")
        groups[dept] = graph.node("group", m.Group(id=dept), dept)
        graph.edge(groups[dept], root, "parent_group")
        reads[dept] = role(dept + "-read", "read", app)
        edits[dept] = role(dept + "-edit", "edit", app)
        graph.edge(groups[dept], reads[dept], "group_role")
        graph.edge(edits[dept], reads[dept], "composite_role")
        composites[edits[dept]] = {reads[dept]}

    count = round(tenant.size * tenant.machine_rate)
    snapshot.services, snapshot.humans = count, tenant.size - count
    machine_ids = set(rng.sample(range(tenant.size), count))
    humans = [i for i in range(tenant.size) if i not in machine_ids]
    # Explicitly authorized normal administrative baselines, including some automation.
    authorized = {humans[-1]: set(admin[:rng.randint(1, 2)])}
    if rng.random() < 0.45:
        authorized[min(machine_ids)] = {admin[0]}

    baseline = {}
    for i in range(tenant.size):
        machine = i in machine_ids
        dept = rng.choice(tenant.departments)
        groups_for_user = {dept}
        if not machine and rng.random() < 0.12:
            groups_for_user.add(rng.choice([d for d in tenant.departments if d != dept]))
        direct = set(authorized.get(i, ()))
        if machine or rng.random() < tenant.editor_rate:
            direct.add(edits[dept])
        if rng.random() < 0.12:
            direct.add(reads[dept])
        if not machine and rng.random() < 0.55:
            direct.add(approve if rng.random() < 0.2 else submit)
        enabled = i in authorized or rng.random() >= 0.06
        kind = "machine" if machine else "human"
        key = graph.node(kind, m.Identity(id=f"u{i}"), None, enabled=enabled)
        if machine:
            graph.edge(key, client(f"service-{i}"), "service_account_of")
        inherited = {common}
        for group in sorted(groups_for_user):
            graph.edge(key, groups[group], "member_of")
            inherited.add(reads[group])
        baseline[i] = (key, direct, inherited, groups_for_user)

    # Intervention selection is independent of row ordering and policy outputs.
    inject = Random(tenant.seed + ":interventions")
    candidates = [i for i in range(tenant.size) if i not in authorized]
    inject.shuffle(candidates)
    selected = {}
    for _ in range(round(tenant.size * anomaly_rate)):
        scenario = inject.choice(SCENARIOS)
        if scenario == "machine_admin":
            machines = [i for i in candidates if i in machine_ids]
            if machines:
                chosen = machines[0]
            else:
                scenario = "peer_outlier"
                chosen = candidates[0]
        else:
            chosen = candidates[0]
        candidates.remove(chosen)
        selected[chosen] = scenario

    truth = {}
    for i, (key, direct, inherited, departments) in baseline.items():
        scenario = selected.get(i, "normal")
        if scenario == "machine_admin":
            added = {inject.choice(admin)}
        elif scenario == "excess_privilege":
            added = set(admin)
        elif scenario == "unusual_combination":
            added = {submit, approve} - direct
        elif scenario == "peer_outlier":
            outside = [d for d in tenant.departments if d not in departments]
            added = {edits[d] for d in inject.sample(outside, min(len(outside), 2))}
        else:
            added = set()
        direct = direct | added
        for target in sorted(direct):
            graph.edge(key, target, "direct_role")
        for target in sorted(expand(direct, inherited, composites)):
            graph.edge(key, target, "inherited_role")
        truth[key] = dict(scenario=scenario, label=int(bool(added)),
                          injected_direct_roles=sorted(added),
                          legitimate_admin_roles=sorted(authorized.get(i, ())))
    for kind in ("group", "role", "client"):
        setattr(snapshot, kind + "s", sum(n["type"] == kind for n in graph.nodes.values()))
    return graph, truth
