# AccessTwin 2.0 implementation roadmap

**Baseline through Task 013.** The project has progressed from scaffolding to a working identity inventory and graph API. The [approved architecture decisions](DECISIONS.md) remain in effect.

## Delivered

| Milestone | Implemented scope |
| --- | --- |
| Phase 0 — Repository foundation | Project layout, ignore rules, architecture and decision records |
| Phase 1 — Local IAM infrastructure | Docker Compose, separate Keycloak and AccessTwin databases on one PostgreSQL server, real Keycloak realm configuration and demo human and machine provisioning |
| Phase 2 — Backend and ingestion | Python 3.12 FastAPI modular monolith, health and readiness routes, SQLAlchemy, Alembic, JWT authentication and organization-aware RBAC |
| Task 012 — Identity snapshots | Read-only Keycloak synchronization, dry runs, transactional publication, historical snapshots and protected paginated inventory APIs |
| Task 013 — Graph foundation | NetworkX directed multigraph, assignment provenance, deterministic graph responses, structural metrics and a protected read API |

## Verification baseline

- The Task 013 regression run passed **119 automated tests** across the backend (95) and scripts (24).
- The [verified live inventory](../backend/IDENTITY_SYNC.md) contains 11 identities, 13 clients, 4 groups and 49 roles. The expected graph size is 77 nodes.
- The browser helper can verify a live graph against the same published inventory. Record live results separately from synthetic regression results.

## Remaining work

### Phase 3 — Risk analysis and contextual policies

The graph foundation and organization-aware RBAC are in place. Planned extensions include:

- Add deterministic checks for excessive privileges and separation-of-duties conflicts. Establish activity evidence before evaluating dormancy.
- Evaluate privilege paths, centrality and blast radius using NetworkX.
- Develop and benchmark ML scoring with scikit-learn, pandas and NumPy alongside rules and graph analysis.
- Explain findings with supporting evidence and evaluate contextual risk policies.
- Add append-only audit logging for policy decisions and later remediation workflows.

### Phase 4 — Analyst dashboard

Build the React, TypeScript and Vite dashboard with a dark theme, collapsible navigation, status bar and configurable widgets. Start with an interactive 2D graph. Add risk evidence, policy management and audit views as the underlying capabilities become available.

### Phase 5 — Administrator-approved remediation

Develop proposals for actions such as revoking a role or disabling a service account. Require explicit administrator approval before any remediation changes Keycloak. Record proposals, decisions, reasons and actions in the audit trail. Re-synchronize after an approved change to verify the outcome.

### Phase 6 — Research and benchmarking

Build reproducible experiments in `experiments/` with local datasets and documented baselines. Evaluate hybrid risk models and consider optional 3D exploration after the 2D experience is established.

## Proposed research direction

**Evidence-verified counterfactual identity analysis** would investigate whether a smaller set of changes can remove unwanted access while preserving required business access. The following experiments are proposed and remain unimplemented.

1. Define unwanted access and independently documented business requirements for human and machine identities.
2. Simulate changes on a copy of a fixed snapshot. Recompute affected assignments, including alternate group and composite paths.
3. Verify predicted outcomes against independent access checks in a controlled environment. Flag unsupported conclusions as uncertain.
4. Compare candidate remediations by change count and disruption. Claim a minimum only when the evaluated search space and objective justify it.
5. Report unwanted access removed, required access retained, number of changes, verification disagreements and runtime.

Simulation results would inform administrator review. The existing read-only synchronization process would retain its current permissions.
