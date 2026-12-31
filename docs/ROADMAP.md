# AccessTwin 2.0 roadmap

## Local MVP through Task 024

| Milestone | Delivered |
| --- | --- |
| Foundation through Task 013 | Local Compose services, FastAPI, JWT and tenant RBAC, read-only Keycloak collection, transactional PostgreSQL snapshots, inventory and directed graph APIs |
| Task 014 | Deterministic rules R001–R005 with role evidence and policy versioning |
| Tasks 015–017 | Synthetic feature export, held-out anomaly benchmarks and optional hybrid advisory |
| Task 018 | Counterfactual grant reconstruction, required-role checks and bounded recommendations |
| Dashboard and Tasks 020–021 | React analyst workspace, PKCE, session and request cancellation, scenario isolation, explicit empty declarations and frontend regressions |
| Task 023 | [Controlled R004 demonstration](../scripts/TASK_023A.md) with a real disposable Keycloak realm, private SQLite publication and verified cleanup |
| Task 024 | [Release instructions and evidence](../README.md), repository checks, offline regression and production build |

## What the evidence covers

- Earlier [PostgreSQL synchronization](../backend/IDENTITY_SYNC.md) captured 11 identities, 13 clients, 4 groups and 49 roles in the demo organization.
- The isolated lab confirmed one accepted role removal out of three candidates. All three were rejected without requirements. It exercised the engines outside the dashboard and production synchronization path.
- [Synthetic benchmarks](../backend/ML_MODELS.md) measure one generated holdout. Operational accuracy and combined advisory performance remain unknown.
- Release verification passed 48 script tests, 15 frontend tests and the production build. See the [verification record](../README.md#verification) for earlier backend coverage.

## Next acceptance gates

1. **Integration.** Reproduce setup from a clean checkout. Verify login, refresh, logout and callback routing in a browser. Exercise auditor and analyst roles against a pinned PostgreSQL snapshot and confirm cross-organization denial.
2. **Evidence integrity.** Separate schema owner and runtime privileges. Enforce append-only published records in PostgreSQL and test rejected updates and deletes. Validate backup and restore procedures.
3. **Deployment.** Harden TLS, reverse proxy routing, headers, credential rotation, monitoring and dependency resolution. Review the Starlette test-client deprecation.
4. **Analyst experience.** Test responsive layouts and parallel graph edges. Extend inventory search beyond page-local filtering and expose older history through pagination.
5. **Research.** Check predicted removals against independent authorization observations in controlled environments. Measure missed alternatives under the eight-edge search bound, required-access loss, runtime and disruption. Evaluate ML across independent populations, seeds and administrator subgroups.
6. **Governance.** Any future change execution requires a separately reviewed write path, explicit approval, append-only audit events and post-change synchronization. Keep the collector read-only. The MVP has no execution endpoint.

Optional 3D exploration remains deferred. See [architecture decisions](DECISIONS.md).
