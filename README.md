# AccessTwin 2.0

AccessTwin models human and machine access in Keycloak. It stores organization-scoped identity snapshots in PostgreSQL and builds a directed graph from a selected snapshot. An analyst can inspect how a role was assigned and distinguish a direct grant from an inherited one.

**Through Task 013**, the backend, identity synchronization and graph API are implemented. The dashboard, risk scoring and remediation workflows are planned.

## What works today

| Area | Implemented behavior |
| --- | --- |
| Local infrastructure | [Docker Compose](compose.yaml) runs Keycloak and one PostgreSQL server with separate databases and credentials for Keycloak and AccessTwin. |
| Application | A Python 3.12 FastAPI modular monolith uses SQLAlchemy sessions and Alembic migrations. |
| Identity and access | A provisioning script creates demo human accounts and machine identities. The API validates Keycloak JWTs and enforces organization-aware role-based access control (RBAC). |
| Inventory | A manually invoked, read-only Keycloak connector collects identities, clients, groups, roles and relationships. Each successful publication preserves earlier snapshots. |
| Graph | NetworkX builds a directed multigraph with relationship evidence, degree counts and weakly connected components. |

## Inspect a snapshot

The protected read APIs share the prefix `/api/v1/organizations/{organization_id}` and require `identities.view` for that organization.

1. Read `GET /sync/status` to find a published snapshot.
2. Browse `/identities`, `/groups`, `/roles` and `/clients` with pagination.
3. Read `GET /graph` for the corresponding nodes, edges and metrics.

Pass the same `snapshot_id` query parameter to the inventory and graph requests to keep the results comparable across new publications. Omitting it selects the latest publication.

## Verification through Task 013

- **Automated tests** — 119 passed, comprising 95 backend tests and 24 script tests. These include offline checks for tenant isolation, snapshot consistency, graph construction and deterministic responses.
- **Live demo inventory** — The verified Keycloak synchronization recorded 8 humans, 3 service accounts, 13 clients, 4 groups and 49 roles. These counts imply 77 graph nodes. The [browser verification helper](scripts/test_keycloak_login.py) supports a separate live check with `--graph`.

## Development guides

Local development targets Windows 11 with Git, Docker Desktop with Compose and Python 3.12. No paid service is required.

| Guide | Purpose |
| --- | --- |
| [Backend setup](backend/README.md) | Local environment, persistence and migrations |
| [Keycloak](backend/KEYCLOAK.md) and [demo provisioning](scripts/TASK_007.md) | Realm setup, human users and service accounts |
| [Authorization](backend/AUTHORIZATION.md) | Organization onboarding, permissions and browser login |
| [Identity synchronization](backend/IDENTITY_SYNC.md) | Read-only service account, dry runs and historical inventory |
| [Graph API](backend/GRAPH.md) | Graph contract, size limits and offline tests |

## Future research

A proposed direction is **evidence-verified counterfactual identity analysis**. If an administrator removed a grant, would the unwanted access disappear through every supported path? Would the user or service still have the access required for its work? The proposed research would compare candidate changes against both conditions and evaluate minimum-change remediation.

See the [architecture](docs/ARCHITECTURE.md), [roadmap](docs/ROADMAP.md) and [approved decisions](docs/DECISIONS.md) for the implementation boundaries and future work.
