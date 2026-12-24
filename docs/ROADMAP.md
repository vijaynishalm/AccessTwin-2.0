# AccessTwin 2.0 — Implementation Roadmap

> **Current Phase:** Phase 0 (Complete — awaiting human review). All subsequent phases are **planned**.

---

## Phase 0: Repository Scaffolding & Documentation (Current — Complete)
- [x] Create base directory structure (`backend/`, `frontend/`, `infrastructure/`, `infrastructure/keycloak/`, `datasets/`, `experiments/`, `scripts/`, `docs/`).
- [x] Add `.gitkeep` placeholders for empty directories.
- [x] Configure `.gitignore` (excluding secrets, venvs, `node_modules`, build outputs, local DBs, logs, IDE files, sensitive datasets, and model artifacts; preserving `.env.example`).
- [x] Author `README.md`, `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`, and `docs/DECISIONS.md`.

---

## Phase 1: Local Infrastructure & IAM Foundation (Planned)
- Create `.env.example` with non-secret configuration templates.
- Author `infrastructure/docker-compose.yml` for PostgreSQL and Keycloak.
- Configure PostgreSQL initialization for separate `keycloak` and `accesstwin` databases and credentials.
- Add Keycloak realm bootstrap/templates for multi-organization testing (human users + service accounts).
- Add Windows 11 helper scripts in `scripts/`.

---

## Phase 2: Backend Core & Digital Twin Ingestion (Planned)
- Initialize Python 3.12 + FastAPI modular monolith in `backend/`.
- Set up database models, migrations, and health/readiness endpoints.
- Implement Keycloak OIDC authentication and Admin API client.
- Build identity ingestion and digital twin synchronization (human identities, service accounts, roles, groups, realms).
- Implement initial append-only audit logging.

---

## Phase 3: Hybrid Risk Engine & Contextual RBAC (Planned)
- Implement `networkx` identity graph construction and path/blast-radius analysis.
- Implement deterministic rule-based risk detectors (dormant accounts, over-privileged service accounts, SoD conflicts).
- Implement ML risk scoring pipeline with `scikit-learn`, `pandas`, and `numpy`.
- Build evidence-based risk explanation formatter.
- Implement RBAC with contextual risk policies.

---

## Phase 4: Cybersecurity Dashboard & 2D Identity Graph (Planned)
- Initialize React + TypeScript + Vite application in `frontend/`.
- Build dark cybersecurity theme, collapsible sidebar, top status bar, and customizable widget grid.
- Implement interactive 2D identity graph visualization.
- Build risk evidence explorer, policy management views, and audit log viewer.

---

## Phase 5: Administrator-Approved Remediation (Planned)
- Implement remediation proposal engine (e.g., role revocation, service account disablement).
- Build administrator approval workflow (approve/reject with reason and audit trail).
- Execute approved remediations against Keycloak realms and re-sync digital twin state.

---

## Phase 6: Research Benchmarking & Future Enhancements (Planned)
- Build reproducible experiment harness in `experiments/` for benchmarking hybrid risk models.
- Document benchmark methodology and metrics.
- Evaluate optional 3D identity graph exploration as a future enhancement.
