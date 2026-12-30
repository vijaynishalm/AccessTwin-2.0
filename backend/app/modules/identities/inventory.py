"""Project only graph fields. No raw representations leave the collector."""
import re
from collections import deque
from graphlib import CycleError, TopologicalSorter

from . import models as m
from .connector import CLIENT, REALM, SyncError, identifier, require


def human_label(row, key, demo_usernames):
    if demo_usernames is True and REALM == "accesstwin-demo-tech":
        username = row.get("username")
        if isinstance(username, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]{0,254}", username):
            return username
    return key


def label(row, field="name"):
    value = row.get(field)
    require(isinstance(value, str) and value.strip() and value.isprintable() and len(value) <= 255)
    return value


def flag(row, field):
    value = row.get(field)
    require(type(value) is bool)
    return value


def count_matches(count, rows):
    require(type(count) is int and count == len(rows))


def assignments(api, path, roles):
    mappings = api.get(path + "/role-mappings")
    require(isinstance(mappings, dict) and set(mappings) <= {"realmMappings", "clientMappings"})
    clients = mappings.get("clientMappings", {})
    require(isinstance(clients, dict))
    batches = [(None, mappings.get("realmMappings", []))]
    for client in clients.values():
        batches.append((identifier(client), client.get("mappings")))
    result = set()
    for owner, rows in batches:
        require(isinstance(rows, list))
        for row in rows:
            key = identifier(row)
            require(key in roles and roles[key]["client_id"] == owner and key not in result)
            result.add(key)
    return result


def expand(direct, inherited, children):
    # A direct role can independently be reachable through another grant.
    pending = list(inherited)
    for role in direct:
        pending.extend(children.get(role, ()))
    reached = set()
    while pending:
        key = pending.pop()
        if key not in reached:
            reached.add(key)
            pending.extend(children.get(key, ()))
    return reached


def collect(api, *, demo_usernames=False):
    users, clients, roles, groups = {}, {}, {}, {}
    brief = {"briefRepresentation": "true"}
    for row in api.pages("/users", **brief):
        key = identifier(row)
        require(not row.get("serviceAccountClientId"))
        users[key] = dict(id=key, enabled=flag(row, "enabled"), service_client_id=None,
                          display_label=human_label(row, key, demo_usernames))
    count_matches(api.get("/users/count"), users)
    require(users)

    sync_client = None
    for row in api.pages("/clients"):
        cid = identifier(row)
        name = label(row, "clientId")
        clients[cid] = dict(id=cid, name=name)
        if flag(row, "serviceAccountsEnabled"):
            account = api.get(f"/clients/{cid}/service-account-user")
            uid = identifier(account)
            require(uid not in users and account.get("serviceAccountClientId", name) == name)
            users[uid] = dict(id=uid, enabled=flag(account, "enabled"), service_client_id=cid,
                              display_label=name)
            if name == CLIENT:
                sync_client = cid
    require(sync_client and len({c["name"] for c in clients.values()}) == len(clients))

    composites = set()
    for owner in [None, *clients]:
        path = f"/clients/{owner}/roles" if owner else "/roles"
        for row in api.pages(path, **brief):
            key = identifier(row)
            require(key not in roles and flag(row, "clientRole") == bool(owner))
            if owner:
                require(row.get("containerId") == owner)
            roles[key] = dict(id=key, name=label(row), client_id=owner)
            if flag(row, "composite"):
                composites.add(key)
    require(any(r["client_id"] is None for r in roles.values()))
    require(any(r["client_id"] for r in roles.values()))
    children = {}
    for key in composites:
        targets = {identifier(r) for r in api.pages(f"/roles-by-id/{key}/composites", **brief)}
        require(targets and targets <= roles.keys())
        children[key] = targets
    try:
        TopologicalSorter(children).prepare()
    except CycleError:
        raise SyncError("Cyclic composite roles") from None

    pending = deque([None])
    group_roles = {}
    while pending:
        parent = pending.popleft()
        path = f"/groups/{parent}/children" if parent else "/groups"
        options = brief if parent else dict(brief, populateHierarchy="false")
        for row in api.pages(path, **options):
            gid = identifier(row)
            require(gid not in groups and row.get("parentId", parent) == parent)
            groups[gid] = dict(id=gid, name=label(row), parent_id=parent)
            group_roles[gid] = assignments(api, f"/groups/{gid}", roles)
            pending.append(gid)
    counts = api.get("/groups/count", top="false")
    require(isinstance(counts, dict))
    count_matches(counts.get("count"), groups)

    memberships, grants = [], []
    for uid in users:
        path = f"/users/{uid}"
        direct = assignments(api, path, roles)
        inherited = set()
        for row in api.pages(path + "/groups", **brief):
            gid = identifier(row)
            require(gid in groups)
            memberships.append(dict(identity_id=uid, group_id=gid))
            while gid:
                inherited.update(group_roles[gid])
                gid = groups[gid]["parent_id"]
        inherited = expand(direct, inherited, children)
        for rid in direct | inherited:
            grants.append(dict(identity_id=uid, role_id=rid, direct=rid in direct,
                               inherited=rid in inherited))

    return {
        m.Client: list(clients.values()), m.Identity: list(users.values()),
        m.Group: list(groups.values()), m.Role: list(roles.values()),
        m.Membership: memberships,
        m.GroupRole: [dict(group_id=g, role_id=r) for g, rs in group_roles.items() for r in rs],
        m.Composite: [dict(role_id=r, child_id=c) for r, cs in children.items() for c in cs],
        m.IdentityRole: grants,
    }
