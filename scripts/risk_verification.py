"""Independent offline expectations for the demo risk API. No backend imports or I/O."""
from collections import Counter, defaultdict
import json
import re
from uuid import uuid5

VERSION = "014.1"
ADMIN = ("accesstwin-api", "organization-admin")
CONFLICT = {ADMIN, ("accesstwin-api", "auditor")}
PRIVILEGED = {ADMIN} | {
    ("realm-management", name)
    for name in ("realm-admin", "manage-users", "manage-clients", "manage-realm", "impersonation")
}
# Exact public text allows no arbitrary provider data in free-text fields.
RULES = {
    "R001": ("high", 1,
             "{n} privileged roles lack a policy approval, exceeding the limit of 1.",
             "Check each listed privilege against the identity's required responsibilities."),
    "R002": ("high", None,
             "Service account has {n} administrative role(s) without a policy approval.",
             "Ask the service owner to verify the need for each administrative grant."),
    "R003": ("medium", None,
             "Disabled identity retains {n} privileged role(s). "
             "This is latent access for review, not evidence of active use.",
             "Confirm retention requirements and review the grants before re-enabling."),
    "R004": ("high", None,
             "Both roles in an explicit separation-of-duties conflict are assigned.",
             "Review the two duties with their owners and confirm independent oversight."),
    "R005": ("medium", 15,
             "{n} distinct effective roles after exclusions exceed the limit of 15.",
             "Compare the listed grants with documented business and service requirements."),
}


def unique_fields(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError
    return data


def safe_resource(label, private):
    if (not isinstance(label, str) or not label or len(label) > 255 or not label.isprintable()
            or label in private or "@" in label or re.search(
                r"(?i)bearer\s|eyJ[\w-]+\.|-----BEGIN|(?:secret|password|token)\s*[:=]", label)):
        raise ValueError
    return label


def expected_findings(graph, own, snapshot):
    """Derive expected grants from validated graph edges, never from assessment counts."""
    nodes = {n["id"]: n for n in graph["nodes"]}
    private = {n["label"] for n in nodes.values() if n["type"] == "human"}
    owners, services = {}, {}
    grants = defaultdict(lambda: defaultdict(set))
    for edge in graph["edges"]:
        source, target, rel = edge["source"], edge["target"], edge["relationship"]
        if rel == "owns_role":
            if target in owners:
                raise ValueError
            owners[target] = source
        elif rel == "service_account_of":
            if source in services:
                raise ValueError
            services[source] = target
        elif rel in ("direct_role", "inherited_role"):
            grants[source][target].add(rel)

    expected = {}
    for identity, node in nodes.items():
        kind = node["type"]
        if kind not in ("human", "machine"):
            continue
        enabled = node["enabled"]
        service = services.get(identity)
        if type(enabled) is not bool or (kind == "machine") != (service is not None):
            raise ValueError
        roles, privileged, conflicts = [], [], []
        refs = set()
        for key, flags in sorted(grants[identity].items()):
            owner = owners.get(key)
            client = safe_resource(nodes[owner]["label"], private) if owner else None
            name = safe_resource(nodes[key]["label"], private)
            ref = (client, name)
            if ref in refs:
                raise ValueError
            refs.add(ref)
            role = dict(role_id=key, scope="client" if owner else "realm", client_id=owner,
                        client=client, name=name, direct="direct_role" in flags,
                        inherited="inherited_role" in flags,
                        privilege_status="unapproved" if ref in PRIVILEGED else "unclassified")
            roles.append(role)
            if ref in PRIVILEGED:
                privileged.append(role)
            if ref in CONFLICT:
                conflicts.append(role)

        matches = {
            "R001": privileged if enabled and len(privileged) > 1 else [],
            "R002": privileged if enabled and kind == "machine" else [],
            "R003": privileged if not enabled else [],
            "R004": conflicts if enabled and CONFLICT <= refs else [],
            "R005": roles if enabled and len(roles) > 15 else [],
        }
        for rule, evidence in matches.items():
            if not evidence:
                continue
            severity, limit, explanation, action = RULES[rule]
            pair = [r["role_id"] for r in evidence] if rule == "R004" else []
            uid = str(uuid5(own, "|".join([snapshot, identity, rule, *pair, VERSION])))
            expected[uid] = dict(
                finding_id=uid, rule_id=rule, identity_id=identity, identity_type=kind,
                organization_id=str(own), snapshot_id=snapshot, policy_version=VERSION,
                severity=severity, explanation=explanation.format(n=len(evidence)),
                recommended_action=action,
                evidence=dict(enabled=enabled, service_client_id=service, roles=evidence,
                              count=len(evidence), limit=limit),
            )
    return expected


def canonical(value):
    # JSON comparison keeps bool distinct from integer 0/1.
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def validate_assessment(body, graph, own, snapshot, tokens):
    """Return validated aggregate counts only. Caller suppresses malformed-response errors."""
    data = json.loads(body, object_pairs_hook=unique_fields)
    encoded = canonical(data)
    if any(token and token in encoded for token in tokens):
        raise ValueError
    if (set(data) != {"organization_id", "snapshot_id", "policy_version", "evaluated_rules",
                      "severity_counts", "findings"}
            or data["organization_id"] != str(own) or data["snapshot_id"] != snapshot
            or data["policy_version"] != VERSION or data["evaluated_rules"] != list(RULES)
            or not isinstance(data["findings"], list)):
        raise ValueError
    remaining = expected_findings(graph, own, snapshot)
    counts = Counter(high=0, medium=0, low=0)
    for finding in data["findings"]:
        # Popping the expected UUIDv5 rejects duplicate, unknown and malformed identifiers.
        expected = remaining.pop(finding["finding_id"], None)
        if expected is None or canonical(finding) != canonical(expected):
            raise ValueError
        counts[finding["severity"]] += 1
    if remaining or canonical(counts) != canonical(data["severity_counts"]):
        raise ValueError
    return counts


def validate_hybrid(body, rules_body, graph, tokens):
    """Compare with the already verified Task 014 response for this demo snapshot."""
    data = json.loads(body, object_pairs_hook=unique_fields)
    encoded = canonical(data)  # Reject NaN and infinities anywhere in the response.
    kinds = {n["id"]: n["type"] for n in graph["nodes"] if n["type"] in ("human", "machine")}
    counts = Counter(kinds.values())
    if (any(t and t in encoded for t in tokens)
            or canonical(data["rules"]) != canonical(json.loads(rules_body))
            or data["model_status"] != "available"
            or not re.fullmatch(r"016\.1-[0-9a-f]{12}", data["model_version"])
            or data["experimental"] is not True or data["insufficient_data"] is not True
            or data["outside_synthetic_size_range"] is not True
            or type(data["identity_count"]) is not int or data["identity_count"] != len(kinds)
            or not kinds or not isinstance(data["identities"], list)):
        raise ValueError
    for row in data["identities"]:
        kind = kinds.pop(row["identity_id"])
        if (type(row["same_kind_peers"]) is not int or row["same_kind_peers"] != counts[kind] - 1
                or not isinstance(row["outside_normal_range"], list)):
            raise ValueError
        flags = 0
        for name in ("isolation_forest", "lof"):
            signal = row[name]
            if (set(signal) != {"score", "threshold", "flagged"}
                    or any(type(signal[k]) not in (float, int) for k in ("score", "threshold"))
                    or signal["flagged"] is not (signal["score"] >= signal["threshold"])):
                raise ValueError
            flags += signal["flagged"]
        if (row["agreement"] != ("neither_flagged", "split", "both_flagged")[flags]
                or row["advisory_review"] is not (flags > 0)):
            raise ValueError
    if kinds:
        raise ValueError
