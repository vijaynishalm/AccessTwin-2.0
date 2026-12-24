# AccessTwin 2.0 — Architecture

> **Status Note:** This document describes the **approved target architecture** for AccessTwin 2.0. None of the runtime components described below have been implemented yet (Phase 0 covers scaffolding and documentation only).

---

## 1. Architectural Style

AccessTwin 2.0 is designed as a **modular monolith** in Python 3.12 and FastAPI, paired with a React + TypeScript + Vite single-page application and backed by PostgreSQL and Keycloak via Docker Compose.

Choosing a modular monolith provides clear domain boundaries (identity ingestion, digital twin graph, risk analysis, policy/RBAC, remediation, audit logging) without the operational overhead of distributed microservices during local development and research benchmarking.

---

## 2. Planned System Context

```text
+-------------------------------------------------------------------+
|                        Browser (Windows 11)                       |
|   React + TypeScript + Vite Cybersecurity Dashboard               |
|   - Collapsible sidebar, top status bar, customizable widgets     |
|   - Interactive 2D Identity Graph (3D optional in future version) |
+---------------------------------+---------------------------------+
                                  | HTTPS / REST (Planned)
                                  v
+-------------------------------------------------------------------+
|                AccessTwin Backend (Modular Monolith)              |
|                  Python 3.12 + FastAPI                            |
|  +-----------------+  +--------------------+  +----------------+  |
|  | Identity & Sync |  | Digital Twin Graph |  | Risk Engine    |  |
|  | (Human + Svc)   |  | (NetworkX)         |  | (Rules + ML)   |  |
|  +-----------------+  +--------------------+  +----------------+  |
|  +-----------------+  +--------------------+  +----------------+  |
|  | RBAC & Context  |  | Remediation        |  | Audit Log      |  |
|  | Policies        |  | (Admin-Approved)   |  |                |  |
|  +-----------------+  +--------------------+  +----------------+  |
+----------------+---------------------------------+----------------+
                 |                                 |
                 | OIDC / Admin API (Planned)      | SQL (Planned)
                 v                                 v
+--------------------------------+   +------------------------------+
|          Keycloak IAM          |   |      PostgreSQL Server       |
|  - Separate realm per org      |   |  - DB 1: keycloak            |
|  - Human & service accounts    |   |  - DB 2: accesstwin          |
+----------------+---------------+   |  - Separate credentials/DB   |
                 |                   +--------------+---------------+
                 +----------------------------------+
```

---

## 3. Core Planned Components

### 3.1 Identity Provider (Keycloak)
- **Real Keycloak IAM** running locally in Docker Compose.
- **Multi-organization isolation:** Separate Keycloak **realm per organization**.
- Supports both **human identities** and **non-human service accounts** (e.g., OAuth2/OIDC clients, service account users, roles, and group memberships).

### 3.2 Data Layer (PostgreSQL)
- **One PostgreSQL server** shared by the local stack, configured with:
  - A dedicated database and credentials for **Keycloak**.
  - A dedicated database and credentials for **AccessTwin**.
- Credentials will be supplied via local `.env` files (excluded from Git), with `.env.example` providing non-secret templates in a later phase.

### 3.3 Backend Modules (Python 3.12 + FastAPI)
Planned internal modules inside `backend/`:
1. **IAM Connector & Sync:** Synchronizes realms, users, service accounts, roles, groups, and entitlements from Keycloak into AccessTwin's digital twin model.
2. **Digital Twin Graph:** Models identities, roles, permissions, and resources as a graph using `networkx`.
3. **Hybrid Risk Analysis Engine:**
   - **Rule-Based Analyzer:** Deterministic checks for excessive privileges, dormant accounts, separation-of-duties (SoD) conflicts, and policy violations.
   - **ML Risk Scorer:** Anomaly and risk scoring using `scikit-learn`, `pandas`, and `numpy`.
   - **Graph-Based Analyzer:** Centrality, blast-radius, and privilege-escalation path analysis using `networkx`.
   - **Evidence Generator:** Produces human-readable, evidence-based explanations for every flagged risk.
4. **RBAC & Contextual Risk Policies:** Evaluates role assignments alongside contextual signals (e.g., account type, realm, risk score, entitlement sensitivity).
5. **Remediation Workflow:** Proposes least-privilege or containment actions; requires **explicit administrator approval** before executing changes against Keycloak.
6. **Audit Logging:** Immutable append-only audit trail recording risk detections, policy evaluations, administrator approvals/rejections, and remediation actions.

### 3.4 Frontend Dashboard (React + TypeScript + Vite)
Planned UI inside `frontend/`:
- **Dark cybersecurity aesthetic** optimized for SOC/IAM analysts.
- **Layout:** Collapsible navigation sidebar, top status bar, and customizable dashboard widgets.
- **Interactive 2D Identity Graph:** Visualizes human/service-account relationships, roles, and risk paths (with optional 3D exploration deferred to a future version).
- **Evidence & Remediation Views:** Displays risk breakdowns, contributing evidence, and administrator approval queues.

### 3.5 Research & Benchmarking (`experiments/` & `datasets/`)
- Reproducible experiment scripts for evaluating rule-based, ML, and graph-based risk models.
- Local datasets and trained model artifacts are excluded from Git via `.gitignore`.

---

## 4. Non-Functional Principles
- **Zero mandatory paid services or APIs:** Everything runs locally using open-source software.
- **Windows 11 first-class local development:** Scripts and Docker Compose configurations will account for Windows 11 paths, line endings, and Docker Desktop behavior.
- **Security by default:** No hardcoded secrets, credentials, or API keys in source control.
