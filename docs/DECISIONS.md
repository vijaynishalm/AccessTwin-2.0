# AccessTwin 2.0 — Architecture Decision Records (ADRs)

ADR-001 through ADR-008 describe the original architecture. ADR-009 through ADR-011 record how the local MVP handles simulations, experimental evidence and verification.

---

## ADR-001: Modular Monolith Backend (Python 3.12 + FastAPI)
- **Status:** Approved
- **Decision:** Build the backend as a modular monolith using Python 3.12 and FastAPI rather than separate microservices.
- **Rationale:** Simplifies local development on Windows 11, keeps data-science libraries (`scikit-learn`, `numpy`, `networkx`) in-process with the API, and enforces clean module boundaries without distributed systems overhead.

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
- **Decision:** Combine rule-based checks, `scikit-learn`/`numpy` ML scoring, and `networkx` graph analysis, paired with evidence-based explanations.
- **Rationale:** Rules provide reproducible findings with grant evidence. Experimental detectors suggest review of unusual graph features. Their scores convey no calibrated confidence and cannot authorize remediation.

## ADR-006: 2D Identity Graph First, 3D Optional Later
- **Status:** Approved
- **Decision:** Deliver an interactive 2D identity graph as the primary visualization; defer 3D exploration to an optional future version.
- **Rationale:** 2D graphs provide superior readability, label legibility, and analyst ergonomics for dense enterprise permission networks.

## ADR-007: Administrator-Approved Remediation & Audit Logging
- **Status:** Approved
- **Decision:** Any future execution path must require administrator approval and record decisions and actions in an audit log. Execution and that audit trail remain future work.
- **Rationale:** Prevents accidental lockouts or service outages from automated false positives while preserving accountability.

## ADR-008: Local-First, Zero Mandatory Paid Services
- **Status:** Approved
- **Decision:** Avoid mandatory paid APIs or cloud services; support reproducible local development on Windows 11 via Docker Compose.
- **Rationale:** Keeps the platform self-contained, reproducible for research benchmarking, and free of external billing dependencies.

## ADR-009 — Snapshot-scoped simulation and recommendation

**Status** — Implemented in the local MVP.

Evaluate changes on a graph copy under the same organization, snapshot and server policy. Reconstruct inherited paths and reject proposals that lose declared roles, leave safety unknown or introduce findings. Missing requirements mean unknown safety. An explicit empty set allows loss of all roles for that identity and requires UI confirmation.

Bound the search to singles and pairs among the first eight eligible edges and return up to five proposals. This caps work at 36 combinations and limits optimality claims. No proposal changes Keycloak. Application-level preservation of history still needs database enforcement.

## ADR-010 — Separate experimental evidence from policy evidence

**Status** — Implemented in the local MVP.

The deterministic assessment governs simulation and recommendation. The optional hybrid response preserves it even when scoring fails. Publish [synthetic detector metrics](../backend/ML_MODELS.md) with population and subgroup limits. Avoid extrapolating those results to live employees or service accounts.

## ADR-011 — Disposable positive-risk verification

**Status** — Implemented and demonstrated in Task 023.

Use a dedicated Keycloak realm, restricted collector and in-memory SQLite adapter to exercise the engines without changing the existing demo realm. The adapter omits PostgreSQL locking and historical removal review. The [live experiment](../scripts/TASK_023A.md) verifies modelled access preservation. Browser integration, PostgreSQL publication and independent runtime authorization checks require separate evidence.
