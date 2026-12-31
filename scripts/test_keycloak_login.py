"""Manual Keycloak PKCE smoke test. Run directly with Python 3.12."""
import argparse
import asyncio
import base64
import hashlib
import http.client
import json
import secrets
import sys
import webbrowser
from collections import Counter
from datetime import datetime
from uuid import UUID, uuid4
from urllib.parse import parse_qs, urlencode

if __package__:
    from . import simulation_verification
    from .risk_verification import unique_fields, validate_assessment, validate_hybrid
else:
    import simulation_verification
    from risk_verification import unique_fields, validate_assessment, validate_hybrid

ISSUER = "http://localhost:8080/realms/accesstwin-demo-tech/protocol/openid-connect"
CLIENT = "accesstwin-frontend"
CALLBACK = "/auth/callback"
REDIRECT = "http://localhost:5173" + CALLBACK
ME = "/api/v1/auth/me"


def authorization_url(verifier, state):
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return ISSUER + "/auth?" + urlencode({
        "client_id": CLIENT,
        "redirect_uri": REDIRECT,
        "response_type": "code",
        "response_mode": "form_post",
        "scope": "openid",
        "prompt": "login",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })


async def read_callback(reader, state):
    # Accept only the bounded, fixed-length form sent by the browser.
    headers = (await reader.readuntil(b"\r\n\r\n")).decode("ascii").split("\r\n")
    if headers[0] != f"POST {CALLBACK} HTTP/1.1":
        raise ValueError
    fields = {}
    for line in headers[1:-2]:
        name, sep, value = line.partition(":")
        name = name.lower()
        if not sep or name in fields:
            raise ValueError
        fields[name] = value.strip()
    if (fields.get("host") != "localhost:5173"
            or "transfer-encoding" in fields
            or fields.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded"):
        raise ValueError
    size = int(fields["content-length"])
    if not 0 < size <= 16384:
        raise ValueError
    body = await reader.readexactly(size)
    form = parse_qs(body.decode("ascii"), keep_blank_values=True,
                    strict_parsing=True, max_num_fields=16)
    states = form.get("state", [])
    if len(states) != 1 or not secrets.compare_digest(states[0], state):
        raise ValueError
    if "error" in form:
        return None
    codes = form.get("code", [])
    if len(codes) != 1 or not codes[0]:
        raise ValueError
    return codes[0]


async def login(verifier):
    state = secrets.token_urlsafe(32)
    result = asyncio.get_running_loop().create_future()

    async def handle(reader, writer):
        try:
            try:
                code = await asyncio.wait_for(read_callback(reader, state), 5)
                if result.done():
                    raise ValueError
                result.set_result(code)
                status = b"200 OK"
            except Exception:
                status = b"400 Bad Request"
            writer.write(b"HTTP/1.1 " + status + b"\r\nConnection: close\r\n"
                         b"Cache-Control: no-store\r\nReferrer-Policy: no-referrer\r\n"
                         b"Content-Type: text/plain\r\n\r\nCheck the terminal for results.")
            await asyncio.wait_for(writer.drain(), 2)
        except Exception:
            pass  # Never log a request or a client disconnect.
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass  # Browser disconnected.

    async with await asyncio.start_server(handle, "127.0.0.1", 5173, limit=16384):
        if not webbrowser.open(authorization_url(verifier, state)):
            raise RuntimeError
        return await asyncio.wait_for(result, 180)


def run_login(verifier):
    # Avoid a pending Proactor accept attaching after the callback server closes.
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    return asyncio.run(login(verifier), loop_factory=factory)


def exchange(code, verifier):
    body = urlencode({"grant_type": "authorization_code", "client_id": CLIENT,
                      "redirect_uri": REDIRECT, "code": code, "code_verifier": verifier})
    # HTTPConnection makes one direct request without proxy, netrc or redirect handling.
    conn = http.client.HTTPConnection("localhost", 8080, timeout=10)
    try:
        conn.request("POST", ISSUER.split(":8080", 1)[1] + "/token", body,
                     {"Content-Type": "application/x-www-form-urlencoded"})
        with conn.getresponse() as response:
            print(f"Token exchange HTTP {response.status}")
            if response.status != 200:
                raise ValueError
            data = json.loads(response.read(131073))
            tokens = data["access_token"], data["id_token"]
            if not all(isinstance(t, str) and t and t.isascii() and t.isprintable()
                       and " " not in t for t in tokens):
                raise ValueError
            return tokens
    finally:
        conn.close()


PERMISSIONS = "/api/v1/auth/permissions"
ORGS = "/api/v1/auth/verify/organizations"
# Independent expectations so a regression in the backend policy fails verification.
READ = {"identities.view", "risks.view", "audit.view"}
ANALYZE = READ | {"risks.investigate", "simulations.run", "remediation.recommend"}
EXPECTED = {
    "auditor": READ,
    "security-analyst": ANALYZE,
    "organization-admin": ANALYZE | {"resources.manage", "remediation.approve"},
}
KNOWN = {"organizations.manage"}.union(*EXPECTED.values())


def check(label, path, token, expected, validate=None, *, raw=False, limit=16384, payload=None):
    conn = http.client.HTTPConnection("127.0.0.1", 8000, timeout=10)
    status = None
    try:
        headers = {} if token is None else {"Authorization": "Bearer " + token}
        if payload is None:
            conn.request("GET", path, headers=headers)
        else:
            headers["Content-Type"] = "application/json"
            conn.request("POST", path, body=json.dumps(payload).encode(), headers=headers)
        with conn.getresponse() as response:
            status = response.status
            ok = status == expected
            if ok and validate:
                body = response.read(limit + 1)
                ok = len(body) <= limit and validate(body if raw else json.loads(body))
    except Exception:
        ok = False
    finally:
        conn.close()
    result = f" HTTP {status}" if status is not None else ""
    print(f"{label}{result} {'PASS' if ok else 'FAIL'}")
    return ok


INVENTORY = "/api/v1/organizations"
TOTALS = {"identities": 11, "clients": 13, "groups": 4, "roles": 49}
COUNTS = {"humans": 8, "services": 3, "clients": 13, "groups": 4, "roles": 49}


def read_inventory(access, own, snapshot, resource, size):
    """Bound requests by expected counts, including an empty page after the end."""
    total = TOTALS[resource]
    rows = {}
    offset = 0

    def validate(page):
        items = page["items"]
        length = min(size, total - offset)
        if (page["snapshot_id"] != snapshot or not isinstance(items, list)
                or len(items) != length or page["has_more"] is not (offset + length < total)):
            return False
        for row in items:
            key = row["id"]
            if (row["organization_id"] != str(own) or row["snapshot_id"] != snapshot
                    or not isinstance(key, str) or not key.strip() or key in rows):
                return False
            client = row["service_client_id"] if resource == "identities" else None
            if client is not None and (not isinstance(client, str) or not client.strip()):
                return False
            rows[key] = client
        return True

    while True:
        query = urlencode(dict(snapshot_id=snapshot, offset=offset, limit=size))
        path = f"{INVENTORY}/{own}/{resource}?{query}"
        if not check(f"{resource} offset={offset} limit={size}", path, access, 200, validate):
            return None
        if offset == total:
            return rows
        offset = len(rows)


GRAPH_TYPES = {"human": 8, "machine": 3, "client": 13, "group": 4, "role": 49}
GRAPH_RELATIONS = {
    "member_of": ("identity", "group", "sync_memberships"),
    "parent_group": ("group", "group", "sync_groups.parent_id"),
    "direct_role": ("identity", "role", "sync_identity_roles.direct"),
    "inherited_role": ("identity", "role", "sync_identity_roles.inherited"),
    "group_role": ("group", "role", "sync_group_roles"),
    "composite_role": ("role", "role", "sync_composites"),
    "owns_role": ("client", "role", "sync_roles.client_id"),
    "service_account_of": ("machine", "client", "sync_identities.service_client_id"),
}


def component_count(neighbors):
    remaining = set(neighbors)
    count = 0
    while remaining:
        count += 1
        pending = [remaining.pop()]
        while pending:
            found = neighbors[pending.pop()] & remaining
            remaining.difference_update(found)
            pending.extend(found)
    return count


def validate_graph(data, own, snapshot, published_at, inventory):
    meta = data["snapshot"]
    if (meta["organization_id"] != str(own) or meta["snapshot_id"] != snapshot
            or datetime.fromisoformat(meta["published_at"]) != published_at):
        return False
    expected = {}
    for key, client in inventory["identities"].items():
        kind = "human" if client is None else "machine"
        expected[f"{kind}:{key}"] = kind
    for kind in ("client", "group", "role"):
        expected.update({f"{kind}:{key}": kind for key in inventory[kind + "s"]})
    nodes, edges = data["nodes"], data["edges"]
    if (not isinstance(nodes, list) or not isinstance(edges, list) or len(nodes) != 77
            or Counter(expected.values()) != GRAPH_TYPES
            or {node["id"]: node["type"] for node in nodes} != expected):
        return False

    incoming, outgoing = Counter(), Counter()
    neighbors = {key: set() for key in expected}
    relations = dict.fromkeys(GRAPH_RELATIONS, 0)
    seen = set()
    for edge in edges:
        source, target, relation = edge["source"], edge["target"], edge["relationship"]
        source_type, target_type, evidence = GRAPH_RELATIONS[relation]
        allowed = ("human", "machine") if source_type == "identity" else (source_type,)
        if (expected.get(source) not in allowed or expected.get(target) != target_type
                or edge["evidence"] != evidence or edge["id"] in seen
                or edge["id"] != f"{source}|{relation}|{target}"):
            return False
        seen.add(edge["id"])
        relations[relation] += 1
        outgoing[source] += 1
        incoming[target] += 1
        neighbors[source].add(target)
        neighbors[target].add(source)
    if not relations["direct_role"] or not relations["inherited_role"]:
        return False

    for node in nodes:
        key = node["id"]
        for field, value in (("in_degree", incoming[key]), ("out_degree", outgoing[key]),
                             ("degree", incoming[key] + outgoing[key])):
            if type(node[field]) is not int or node[field] != value:
                return False
    components = component_count(neighbors)
    metrics = data["metrics"]
    for field, value in (("total_nodes", len(nodes)), ("total_edges", len(edges)),
                         ("weakly_connected_components", components)):
        if type(metrics[field]) is not int or metrics[field] != value:
            return False
    for field, values in (("nodes_by_type", GRAPH_TYPES), ("edges_by_relationship", relations)):
        if metrics[field] != values or any(type(v) is not int for v in metrics[field].values()):
            return False
    print(f"Nodes={len(nodes)} edges={len(edges)} weak components={components}")
    print(" ".join(f"{kind}={count}" for kind, count in GRAPH_TYPES.items()))
    print(f"Direct roles={relations['direct_role']} inherited roles={relations['inherited_role']}")
    return True


def verify_risks(access, own, other, snapshot, graph, id_token, *, hybrid=False):
    if own == other:
        return False
    tokens = (access, id_token)

    def validate(body):
        counts = validate_assessment(body, graph, own, snapshot, tokens)
        print(f"Findings={sum(counts.values())} high={counts['high']} "
              f"medium={counts['medium']} low={counts['low']}")
    def denial(message):
        return lambda body: json.loads(body, object_pairs_hook=unique_fields) == {"detail": message}

    def probe(resource, label, validator):
        path = f"{INVENTORY}/{own}/{resource}?" + urlencode({"snapshot_id": snapshot})
        first = None

        def capture(body):
            nonlocal first
            validator(body)
            first = body
            return True

        options = dict(raw=True, limit=8 * 1024 * 1024)
        valid = check(label, path, access, 200, capture, **options)
        repeat = valid and check(f"{resource} deterministic replay", path, access, 200,
                                 lambda body: body == first, **options)
        missing = check(f"Unauthenticated {resource}", path, None, 401, denial("Unauthorized"), raw=True)
        denied = check(f"Other organization {resource}", f"{INVENTORY}/{other}/{resource}",
                       access, 403, denial("Forbidden"), raw=True)
        return first if repeat and missing and denied else None

    rules = probe("risks", "Risk policy, snapshot and graph evidence", validate)
    if rules is None:
        return False
    return not hybrid or probe(
        "risks/hybrid", "Hybrid models, advisory scores, adequacy and policy",
        lambda body: validate_hybrid(body, rules, graph, tokens)) is not None


def verify_simulation(access, own, other, snapshot, graph_body, role):
    if own == other:
        return False
    try:
        cases, recommendation, alternative = simulation_verification.plan(
            json.loads(graph_body, object_pairs_hook=unique_fields), own, snapshot)
    except Exception:
        print("Simulation baseline evidence FAIL")
        return False
    query = "?" + urlencode({"snapshot_id": snapshot})
    results = []
    options = dict(raw=True, limit=8 * 1024 * 1024)

    def denial(message):
        return lambda body: json.loads(body, object_pairs_hook=unique_fields) == {"detail": message}

    for resource, permission, probes in (
        ("simulations", "simulations.run", cases),
        ("recommendations", "remediation.recommend",
         [({"identity_id": recommendation["identity_id"]}, recommendation)]),
    ):
        path = f"{INVENTORY}/{own}/{resource}" + query
        payload = probes[0][0]
        results.append(check(f"Unauthenticated {resource}", path, None, 401,
                             denial("Unauthorized"), payload=payload, **options))
        results.append(check(f"Other organization {resource}", f"{INVENTORY}/{other}/{resource}" + query,
                             access, 403, denial("Forbidden"), payload=payload, **options))
        if permission not in EXPECTED[role]:
            results.append(check(f"Role denied {resource}", path, access, 403,
                                 denial("Forbidden"), payload=payload, **options))
            continue
        for request, expected in probes:
            results.append(check(f"Authorized {resource}", path, access, 200,
                                 lambda body: simulation_verification.validate(body, expected),
                                 payload=request, **options))

    results.append(check("Published graph unchanged", f"{INVENTORY}/{own}/graph" + query,
                         access, 200, lambda body: body == graph_body, **options))
    if all(results) and "simulations.run" in EXPECTED[role]:
        print(f"Permission differences and unknown safety PASS cases={len(cases)}")
        print("Alternative access PASS" if alternative else "Alternative access not present")
    return all(results)


def verify_graph(access, own, other, snapshot, published_at, inventory, *,
                 risk_id_token=None, hybrid=False, simulation_role=None):
    if own == other:
        return False
    path = f"{INVENTORY}/{own}/graph?" + urlencode({"snapshot_id": snapshot})
    first = None

    def validate(body):
        nonlocal first
        if not validate_graph(json.loads(body, object_pairs_hook=unique_fields),
                              own, snapshot, published_at, inventory):
            return False
        first = body
        return True

    options = dict(raw=True, limit=8 * 1024 * 1024)
    valid = check("Graph snapshot, nodes, edges and metrics", path, access, 200, validate, **options)
    repeat = valid and check("Graph deterministic replay", path, access, 200,
                             lambda body: body == first, **options)
    denied = check("Other organization graph", f"{INVENTORY}/{other}/graph", access, 403)
    if not repeat or not denied:
        return False
    if risk_id_token is not None and not verify_risks(
            access, own, other, snapshot, json.loads(first), risk_id_token, hybrid=hybrid):
        return False
    return simulation_role is None or verify_simulation(access, own, other, snapshot, first, simulation_role)


def verify_inventory(access, own, other, *, graph=False, risk_id_token=None, hybrid=False,
                     simulation_role=None):
    if own == other:
        return False
    snapshot = None
    published_at = None

    def published(page):
        nonlocal snapshot, published_at
        if (not isinstance(page["items"], list) or len(page["items"]) != 1
                or type(page["has_more"]) is not bool):
            return False
        row = page["items"][0]
        published_at = datetime.fromisoformat(row["published_at"])
        if row["organization_id"] != str(own) or published_at.tzinfo is None:
            return False
        snapshot = str(UUID(row["snapshot_id"]))
        return all(type(row[k]) is int and row[k] == n for k, n in COUNTS.items())

    status = check("Published snapshot and counts", f"{INVENTORY}/{own}/sync/status?limit=1",
                   access, 200, published)
    foreign = [check(f"Other organization {resource}", f"{INVENTORY}/{other}/{resource}",
                     access, 403) for resource in ("sync/status", *TOTALS)]
    if not status:
        return False

    inventory = {}
    for resource, total in TOTALS.items():
        first = read_inventory(access, own, snapshot, resource, 8)
        second = read_inventory(access, own, snapshot, resource, 3)
        if first is None or second is None or list(first.items()) != list(second.items()):
            print(f"{resource} pagination FAIL")
            return False
        inventory[resource] = first
        print(f"{resource} total={total} pagination PASS")

    links = [v for v in inventory["identities"].values() if v is not None]
    humans = len(inventory["identities"]) - len(links)
    valid = (humans == COUNTS["humans"] and len(links) == len(set(links)) == COUNTS["services"]
             and set(links) <= inventory["clients"].keys())
    print(f"Humans={humans} service accounts={len(links)} client links {'PASS' if valid else 'FAIL'}")
    if not valid or not all(foreign):
        return False
    return not graph or verify_graph(access, own, other, snapshot, published_at, inventory,
                                     risk_id_token=risk_id_token, hybrid=hybrid, simulation_role=simulation_role)


def verify(access, identity, role, other, *, inventory=False, graph=False, risks=False, hybrid=False,
           simulation=False):
    own = None

    def validate(data):
        nonlocal own
        own = UUID(data["organization_id"])
        permissions = data.get("permissions")
        expected = EXPECTED[role]
        entries = permissions if isinstance(permissions, list) else []
        known = {p for p in entries if isinstance(p, str) and p in KNOWN}
        if known != expected or len(entries) != len(known):
            for label, names in (("Expected", expected), ("Missing", expected - known),
                                 ("Unexpected", known - expected)):
                print(f"{label} permissions: {', '.join(sorted(names)) or 'none'}")
            if not isinstance(permissions, list) or len(entries) != len(known):
                print("Invalid, unknown or duplicate permissions")
            return False
        return own != other

    results = [
        check("Access token", ME, access, 200),
        check("ID token", ME, identity, 401),
        check("Missing token", ME, None, 401),
        check("Permissions", PERMISSIONS, access, 200, validate),
        check("Global administration", ORGS, access, 403),
    ]
    if own is None or own == other:
        return False
    approval = 204 if role == "organization-admin" else 403
    results.extend([
        check("Own organization", f"{ORGS}/{own}/identities", access, 204),
        check("Own approval", f"{ORGS}/{own}/approval", access, approval),
        check("Other organization", f"{ORGS}/{other}/identities", access, 403),
    ])
    if not all(results):
        return False
    if simulation:
        return verify_inventory(access, own, other, graph=True, risk_id_token=identity,
                                hybrid=True, simulation_role=role)
    if risks or hybrid:
        return verify_inventory(access, own, other, graph=True, risk_id_token=identity, hybrid=hybrid)
    return not (inventory or graph) or verify_inventory(access, own, other, graph=graph)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", choices=EXPECTED, default="security-analyst")
    parser.add_argument("--other-organization", type=UUID, default=uuid4())
    parser.add_argument("--inventory", action="store_true",
                        help="Also verify the published Task 012 demo inventory")
    parser.add_argument("--graph", action="store_true",
                        help="Verify the Task 013 demo graph (includes --inventory)")
    parser.add_argument("--risks", action="store_true",
                        help="Verify Task 014 policy 014.1 (includes --graph and --inventory)")
    parser.add_argument("--hybrid", action="store_true",
                        help="Require enabled Task 017 models (includes --risks, --graph and --inventory)")
    parser.add_argument("--simulation", action="store_true",
                        help="Verify Task 018 for the selected role (includes --hybrid and all prior checks)")
    args = parser.parse_args()
    stage = "Browser login or callback"
    try:
        verifier = secrets.token_urlsafe(64)
        code = run_login(verifier)
        if not code:
            raise ValueError
        stage = "Token exchange"
        access, identity = exchange(code, verifier)
        stage = "Authorization checks"
        return 0 if verify(access, identity, args.role, args.other_organization,
                           inventory=args.inventory, graph=args.graph, risks=args.risks,
                           hybrid=args.hybrid, simulation=args.simulation) else 1
    except (Exception, KeyboardInterrupt):
        print(f"{stage} FAIL")
        return 1


if __name__ == "__main__":
    sys.exit(main())
