# AccessTwin 2.0

**Enterprise Identity Digital Twin and Risk Intelligence Platform**

> **Project Status:** Phase 0 (Repository Scaffolding and Documentation) is complete. Backend, frontend, infrastructure containers, and ML/graph pipelines are **planned** and not yet implemented.

---

## Overview

AccessTwin 2.0 is an enterprise identity digital twin and risk intelligence platform designed to model, analyze, and govern both **human identities** and **non-human service accounts** across multi-organization IAM environments.

It combines real identity provider integration (Keycloak with per-organization realms), contextual RBAC risk policies, and a hybrid risk engine (rule-based, machine learning, and graph-based analysis) with evidence-based explanations, administrator-approved remediation, and full audit logging.

---

## Approved Architecture Summary

| Layer | Planned Technology / Design |
| --- | --- |
| **Backend** | Modular monolith using Python 3.12 and FastAPI |
| **Frontend** | React, TypeScript, and Vite (dark cybersecurity dashboard, collapsible sidebar, top status bar, customizable widgets) |
| **Identity Provider (IAM)** | Real Keycloak instance with separate realms per organization |
| **Database** | Single PostgreSQL server with separate databases and credentials for Keycloak and AccessTwin |
| **Local Infrastructure** | Docker Compose (targeted for local development on Windows 11) |
| **Identity Scope** | Human identities and non-human service accounts |
| **Access Control** | RBAC with contextual risk policies |
| **Risk Analysis Engine** | Hybrid rule-based, ML (`scikit-learn`, `pandas`, `numpy`), and graph-based (`networkx`) |
| **Visualization** | Interactive 2D identity graph (optional 3D exploration planned for a future version) |
| **Governance** | Evidence-based risk explanations, administrator-approved remediation, and audit logging |
| **Research** | Reproducible experiments and benchmarking |
| **External Services** | No mandatory paid services or APIs |

---

## Repository Structure

```text
accesstwin-2.0/
├── backend/                 # Planned: Python 3.12 / FastAPI modular monolith
├── frontend/                # Planned: React / TypeScript / Vite dashboard
├── infrastructure/          # Planned: Docker Compose and local infra configs
│   └── keycloak/            # Planned: Keycloak realm templates and config
├── datasets/                # Local datasets (excluded from Git; .gitkeep tracked)
├── experiments/             # Planned: Reproducible ML/graph benchmarking scripts
├── scripts/                 # Planned: Developer & Windows 11 setup utilities
├── docs/                    # Architecture, roadmap, and decision records
│   ├── ARCHITECTURE.md
│   ├── ROADMAP.md
│   └── DECISIONS.md
├── .gitignore
└── README.md
```

---

## Current Status vs. Planned Work

### Completed (Phase 0)
- Initial repository directory structure with `.gitkeep` placeholders.
- `.gitignore` configured for Python, Node/Vite, local databases, logs, IDEs, secrets, datasets, and model artifacts (while keeping `.env.example` trackable).
- Foundational documentation:
  - [Architecture Overview](docs/ARCHITECTURE.md)
  - [Implementation Roadmap](docs/ROADMAP.md)
  - [Architecture Decision Records](docs/DECISIONS.md)

### Planned (Not Yet Implemented)
- Docker Compose setup for PostgreSQL and Keycloak.
- FastAPI modular monolith backend, database migrations, and Keycloak sync/auth.
- Hybrid risk engine (rules, ML scoring, NetworkX graph analysis).
- React + TypeScript + Vite cybersecurity dashboard and 2D identity graph.
- Remediation workflow, audit logging, and research benchmarking suite.

---

## Local Development Prerequisites (Planned)

Future phases will target local development on **Windows 11** using:
- Git
- Docker Desktop (with Docker Compose)
- Python 3.12
- Node.js (LTS) & npm/pnpm

No dependencies, containers, or application code are included in Phase 0.
