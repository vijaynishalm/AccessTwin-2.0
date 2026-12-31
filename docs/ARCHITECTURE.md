# AccessTwin 2.0 architecture

This document describes the local MVP through Task 024. [Architecture decisions](DECISIONS.md) remain the architectural baseline.

## Implemented system

AccessTwin runs as a Python 3.12 FastAPI modular monolith. Local development targets Windows 11. The root [Compose configuration](../compose.yaml) runs real Keycloak IAM and one PostgreSQL server. Keycloak and AccessTwin use separate databases and credentials.

```text
React dashboard -- OIDC authorization code + PKCE --> Keycloak
React dashboard -- bearer access token --> FastAPI
FastAPI -- organization-scoped reads --> AccessTwin database

Manual sync CLI -- read-only Admin REST requests --> Keycloak
Manual sync CLI -- snapshot publication --> AccessTwin database
Keycloak -- private persistence --> Keycloak database
```

Keycloak owns its database. The synchronization CLI reads the Admin REST API and writes only to the AccessTwin database. The API and CLI share SQLAlchemy models. Alembic manages the AccessTwin schema.

## Trust boundaries

- **Provisioning** uses a separate [demo setup script](../scripts/TASK_007.md) to create human users, service accounts, application clients and access assignments. This is an administrative operation.
- **Authentication** validates signed Keycloak access JWTs using issuer-specific keys. The dashboard uses authorization code flow with PKCE and state validation.
- **Authorization** maps the verified issuer's realm to a registered organization UUID. The existing RBAC dependency checks the requested organization and `identities.view` before inventory or graph reads. Platform administration is a separate permission boundary.
- **Synchronization** uses client credentials for the dedicated `accesstwin-sync` service account. Its realm-management grants are limited to viewing users, clients and the realm. The connector currently targets `accesstwin-demo-tech`. The approved design assigns a separate realm to each organization.

See [authentication](../backend/KEYCLOAK.md), [authorization](../backend/AUTHORIZATION.md) and [synchronization setup](../backend/IDENTITY_SYNC.md) for configuration and verification details.

## Snapshot lifecycle

1. The manual CLI takes a per-organization PostgreSQL advisory lock and checks the registered realm before collection.
2. It retrieves human and machine identities, clients, nested groups, realm and client roles, memberships, role mappings and composites. Direct and inherited grants are recorded independently. An identity can hold the same role both ways.
3. It compares two projected reads, checks counts and references, and guards against unexpected removals. Keycloak does not provide an atomic realm-wide read, so matching projections cannot rule out all source omissions.
4. A successful transaction publishes a new snapshot. Failure rolls back the inserts and preserves previous versions. A dry run performs validation without publishing.
5. Composite keys and foreign keys include both organization and snapshot UUIDs. Human labels default to identifiers, with explicit fictional demo username opt-in. Machine labels use public client identifiers.

## Protected read path

All routes below are GET requests under `/api/v1/organizations/{organization_id}`.

| Route | Behavior |
| --- | --- |
| `/sync/status` | Paginated successful snapshot history, newest first |
| `/identities`, `/clients`, `/groups`, `/roles` | Paginated inventory from one published snapshot |
| `/graph` | Complete bounded graph with snapshot metadata, nodes, edges and metrics |

The inventory and graph routes accept an optional `snapshot_id`. The default is the latest successful publication. Every graph query uses the authorized organization UUID and the selected snapshot UUID. A missing or inaccessible snapshot returns HTTP 404 on the graph route.

The graph module builds a NetworkX `MultiDiGraph` in memory. Type-qualified IDs distinguish humans, machines, groups, roles and clients. Directed edges preserve membership, group hierarchy, direct and inherited role grants, group grants, role composition, client ownership and service-account association.

Separate edges retain parallel direct and inherited grants. The API reports degree, in-degree, out-degree, weak components and counts by node and relationship type. It rejects graphs above 5,000 nodes or 20,000 edges without truncation. The [graph contract](../backend/GRAPH.md) documents ordering, evidence and failure responses.

Graph reachability alone cannot establish runtime access. A stored inherited flag records an effective grant in the collected model and may have multiple possible explanations.

## Risk and scenario paths

The same organization-scoped loader feeds GET /risks and GET /risks/hybrid under the organization prefix. Both require risks.view. The server evaluates policy 014.1 on effective grants. Optional detectors add experimental review signals. The [synthetic evaluation](../backend/ML_MODELS.md) documents the training population and holdout.

POST /simulations and POST /recommendations also require simulations.run and remediation.recommend respectively. Both reconstruct effective roles on a graph copy and reassess deterministic findings. Recommendations are bounded to 36 candidates and five returned results. [Required-access semantics](../backend/SIMULATION.md) distinguish unknown requirements from an explicitly empty set. No remediation writes are exposed.

The Vite development proxy forwards relative API and health requests. The React dashboard keeps tokens in memory, cancels superseded work and keys page state by session, organization and snapshot. The server remains responsible for authorization.

## Verification boundaries

The [Task 023 lab](../scripts/TASK_023A.md) uses a separate loopback Keycloak and a single-writer in-memory SQLite publication adapter. Its R004 result covers actual role relationships and engine behavior. Production PostgreSQL locking, live permission enforcement after removal and the browser are outside this experiment. See [release verification](../README.md#verification) and [open work](ROADMAP.md).
