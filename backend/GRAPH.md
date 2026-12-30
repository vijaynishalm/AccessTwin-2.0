# Task 013 · Identity graph

## Read API

`GET /api/v1/organizations/{organization_id}/graph` accepts an optional UUID query parameter `snapshot_id`. Use an authenticated human session with `identities.view`. The existing organization authorization dependency checks the path against the verified issuer mapping and sets Cache-Control to no-store. The database query uses the authorized UUID.

Without a snapshot ID, the graph uses the most recent published snapshot ordered by publication time and then snapshot UUID descending, just like the [identity inventory](IDENTITY_SYNC.md). Pin the returned UUID for reproducible reads. No Keycloak calls, writes, migrations, graph database or background workers are involved.

| HTTP | Result |
| --- | --- |
| 200 | Complete graph, including an empty graph for a published zero-count snapshot |
| 401 / 403 | Missing or invalid authentication / wrong organization or missing permission |
| 404 | No publication, unknown snapshot or a snapshot belonging only to another tenant |
| 409 | Inconsistent inventory, such as missing references or mismatched node counts |
| 413 | More than 5,000 nodes or 20,000 directed relationships |
| 422 | Malformed UUID |
| 503 | Database or NetworkX unavailable |

The limits are per request and include parallel relationships. The loader checks metadata, bounds each table query by the remaining capacity plus one row and checks every emitted edge. An identity-role row may produce two edges. The API never truncates or paginates a graph.

## Response

The JSON object contains four fields.

| Field | Shape |
| --- | --- |
| snapshot | organization_id, snapshot_id, published_at |
| nodes | Sorted by id. Each has id, type, label, degree, in_degree and out_degree. Human and machine nodes also have enabled. |
| edges | Sorted by source, target and relationship. Each has id, source, target, relationship and evidence. |
| metrics | total_nodes, total_edges, nodes_by_type, edges_by_relationship, weakly_connected_components |

Node IDs use `type:KeycloakID`. Types are human, machine, group, role and client. Identity classification depends on the stored service client link. A node ID stays stable across snapshots of the same organization while type and source ID remain unchanged. Keep tenant and snapshot IDs alongside graph data in any future cache. Edge IDs use `source|relationship|target`. The ID alphabet excludes the separator.

Example elements from a synthetic graph:

~~~json
{
  "id": "human:u1",
  "type": "human",
  "label": "demo.user",
  "enabled": true,
  "degree": 1,
  "in_degree": 0,
  "out_degree": 1
}
~~~

~~~json
{
  "id": "human:u1|member_of|group:g1",
  "source": "human:u1",
  "target": "group:g1",
  "relationship": "member_of",
  "evidence": "sync_memberships"
}
~~~

## Evidence and direction

| Relationship | Direction | Evidence |
| --- | --- | --- |
| member_of | identity to group | sync_memberships |
| parent_group | child group to parent group | sync_groups.parent_id |
| direct_role | identity to role | sync_identity_roles.direct |
| inherited_role | identity to role | sync_identity_roles.inherited |
| group_role | group to role | sync_group_roles |
| composite_role | composite role to included role | sync_composites |
| owns_role | client to its role | sync_roles.client_id |
| service_account_of | machine to client | sync_identities.service_client_id |

The projection module selects each table with both scope keys and checks references before NetworkX can implicitly create nodes. The engine constructs an in-memory directed MultiDiGraph with the relationship as the edge key. Direct and inherited flags may both be true. Each edge contributes separately to degree. Total degree is incoming plus outgoing degree. Weak components ignore direction and include isolated nodes. Type and relationship count maps include zero entries.

The graph reports stored evidence only. Inherited flags do not establish a particular inheritance path. Reachability does not establish access, and disabled identities remain visible. No permissions, risk scores or remediation actions are calculated.

Only projected IDs, labels, identity enabled flags, graph structure, publication metadata and metrics are serialized. Human labels follow the snapshot's opt-in demo policy. Missing or unsafe labels fall back to the qualified ID. Keep graph responses private because even pseudonymous IDs and relationships are sensitive.

## Offline tests

From the repository root in PowerShell, use the existing Python 3.12 environment.

~~~powershell
python -B -m unittest discover -s scripts -p 'test_*.py'
Set-Location backend
$py = '.\.venv\Scripts\python.exe'
& $py -B -m pytest -p no:cacheprovider --capture=sys -q -rs tests/test_graph.py
& $py -B -m pytest -p no:cacheprovider --capture=sys -q -rs
~~~

NetworkX is declared as `networkx>=3.4,<4`. Until it is available, the two NetworkX integration tests skip and a valid graph request returns 503. After separately approved dependency setup, rerun both backend commands and confirm that those tests execute. Tests use synthetic snapshots and in-memory SQLite. They do not verify PostgreSQL performance. Memory and CPU use grow with the graph and concurrent requests. There is no shared cache or persistent graph.
