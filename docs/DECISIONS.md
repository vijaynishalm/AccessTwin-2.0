# AccessTwin 2.0 — Architecture Decision Records (ADRs)

This document records the foundational architectural decisions approved prior to Phase 1 implementation.

---

## ADR-001: Modular Monolith Backend (Python 3.12 + FastAPI)
- **Status:** Approved
- **Decision:** Build the backend as a modular monolith using Python 3.12 and FastAPI rather than separate microservices.
- **Rationale:** Simplifies local development on Windows 11, keeps data-science libraries (`scikit-learn`, `pandas`, `numpy`, `networkx`) in-process with the API, and enforces clean module boundaries without distributed systems overhead.

## ADR-002: Frontend Stack (React + TypeScript + Vite)
- **Status:** Approved
- **Decision:** Use React, TypeScript, and Vite for the dark cybersecurity dashboard.
- **Rationale:** Fast local HMR, strong type safety for complex identity/risk schemas, and rich ecosystem support for customizable widget layouts and interactive 2D graph rendering.

## ADR-003: Real Keycloak IAM with Per-Organization Realms
- **Status:** Approved
- **Decision:** Integrate a real Keycloak instance rather than mocking IAM data, using separate realms per organization.
- **Rationale:** Ensures realistic OIDC/Admin API integration, authentic multi-tenant realm isolation, and accurate modeling of both human identities and non-human service accounts.

## ADR-004: Single PostgreSQL Server with Isolated Databases
- **Status:** Approved
- **Decision:** Run one PostgreSQL server in Docker Compose with separate databases and credentials for Keycloak and AccessTwin.
- **Rationale:** Minimizes local memory/CPU footprint on Windows 11 while maintaining strict schema and credential isolation between the IAM provider and the AccessTwin platform.

## ADR-005: Hybrid Risk Analysis (Rules + ML + Graph)
- **Status:** Approved
- **Decision:** Combine rule-based checks, `scikit-learn`/`pandas`/`numpy` ML scoring, and `networkx` graph analysis, paired with evidence-based explanations.
- **Rationale:** Pure rules miss subtle behavioral/structural anomalies, while pure ML lacks deterministic policy enforcement and clear auditability. Combining all three yields explainable, high-confidence risk intelligence.

## ADR-006: 2D Identity Graph First, 3D Optional Later
- **Status:** Approved
- **Decision:** Deliver an interactive 2D identity graph as the primary visualization; defer 3D exploration to an optional future version.
- **Rationale:** 2D graphs provide superior readability, label legibility, and analyst ergonomics for dense enterprise permission networks.

## ADR-007: Administrator-Approved Remediation & Audit Logging
- **Status:** Approved
- **Decision:** All automated remediation proposals require explicit administrator approval before modifying Keycloak state, and all decisions/actions are recorded in an audit log.
- **Rationale:** Prevents accidental lockouts or service outages from automated false positives while preserving accountability.

## ADR-008: Local-First, Zero Mandatory Paid Services
- **Status:** Approved
- **Decision:** Avoid mandatory paid APIs or cloud services; support reproducible local development on Windows 11 via Docker Compose.
- **Rationale:** Keeps the platform self-contained, reproducible for research benchmarking, and free of external billing dependencies.
