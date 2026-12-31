# AccessTwin 2.0

AccessTwin helps a security analyst answer two questions about a Keycloak permission. **Why does this identity have it? What would the identity lose if we removed it?** A direct grant can overlap with a group or composite role. Removing the wrong grant can leave the risk in place or remove access someone needs for work.

The local MVP captures an organization's human and machine identities, explains effective roles in a graph, flags policy violations and compares proposed removals on a copy of a snapshot. An analyst declares which roles must survive. Remediation stops at a recommendation. AccessTwin never applies a simulated change to Keycloak.

[Local setup](#local-setup) · [Analyst workflow](#analyst-workflow) · [R004 experiment](#controlled-r004-experiment) · [Verification](#verification) · [Limits](#release-limits) · [License](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Security](SECURITY.md)

## Architecture

| Component | Responsibility |
| --- | --- |
| React 19, TypeScript, Vite 6 | Dashboard, paginated inventory, interactive 2D graph, risk evidence, simulator and recommendations |
| Keycloak 26.8.4 | Realm-based login and source of users, service accounts, clients and grant relationships |
| Python 3.12, FastAPI, SQLAlchemy, Alembic | Modular API, authorization, schema management and manual synchronization CLI |
| PostgreSQL 17 | One local server with separate Keycloak and AccessTwin databases and database accounts |
| NetworkX | Directed multigraph, relationship evidence and counterfactual reconstruction |
| NumPy and scikit-learn | Optional experimental anomaly detection |

```text
Browser ── authorization code + PKCE ──> Keycloak
Browser ── bearer token via Vite proxy ──> FastAPI ──> AccessTwin PostgreSQL
Read-only collector ── Admin REST ──> Keycloak
Manual sync ── validated inventory ──> new AccessTwin snapshot
Selected snapshot ──> graph ──> rule evidence ──> simulated changes and recommendations
                            └─> optional ML advisory
```

See [architecture](docs/ARCHITECTURE.md), [decisions](docs/DECISIONS.md) and [roadmap](docs/ROADMAP.md).

## Local setup

Use PowerShell on Windows, Git, Docker Desktop with Compose, Python 3.12 and Node.js 24 with npm. Local organization onboarding also uses the PostgreSQL psql client. The frontend tests use Node's native TypeScript support. Use a trusted development machine. Commands below assume the repository root. The [isolated experiment](#controlled-r004-experiment) needs Docker, the backend environment and the cached Keycloak image.

### Install once on a fresh checkout

```powershell
py -3.12 -m venv backend\.venv
& .\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Push-Location frontend
npm.cmd ci
Pop-Location
```

### Start local infrastructure and configure the application

1. Create a private root `.env` from `.env.example` only if one does not already exist. Supply distinct local credentials for Compose. Keep the file out of Git and keep secrets out of `VITE_*` settings. The API and CLI read process settings separately.
2. Start the services below. Wait for PostgreSQL and Keycloak to become available. The host ports are 5433 and 8080 respectively.

```powershell
docker compose up -d postgres keycloak
docker compose ps
```

3. For a new local database, follow the [backend setup](backend/README.md) in a dedicated terminal. Supply only the AccessTwin application database password through the masked prompt. Review migrations before applying them. The expected head is `0002_identity_snapshots`. Back up existing databases before upgrading.
4. Create the `accesstwin-demo-tech` realm and configure [Keycloak login](backend/KEYCLOAK.md) and [application roles and organization onboarding](backend/AUTHORIZATION.md). Register the exact callback `http://localhost:5173/auth/callback`, web origin `http://localhost:5173` and post-logout redirect `http://localhost:5173`. Use the [demo provisioning guide](scripts/TASK_007.md) only for a deliberate administrative setup. Assign an analyst role for simulations.
5. Configure the dedicated read-only `accesstwin-sync` service account following [identity synchronization](backend/IDENTITY_SYNC.md), including the default `kc-admin-api` scope. Skip previously completed setup steps.

### Start the API and dashboard

In a backend terminal with `ACCESSTWIN_DB_PASSWORD` supplied by the approved local credential provider, run the following for an already migrated database. Skip this command if the backend setup already started Uvicorn.

```powershell
Set-Location backend
$env:ACCESSTWIN_HYBRID_ML = '0'
& .\.venv\Scripts\python.exe -B -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

In a second terminal at the repository root, verify liveness and database readiness, then start Vite.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/ready
Set-Location frontend
npm.cmd run dev
```

Open [the dashboard](http://localhost:5173) and sign in. [API docs](http://127.0.0.1:8000/docs) describe the local endpoints. Readiness checks database connectivity only. A fresh organization has no inventory until the first successful sync. Stop the foreground processes with Ctrl+C. From the root, `docker compose stop` stops these local services while retaining their data.

## Authentication and RBAC

The public client uses authorization code flow with PKCE S256 and single-use, state-checked transactions that expire after ten minutes. The browser keeps access and refresh tokens in memory. It ignores ID tokens. The backend verifies RS256 signatures, configured issuer, audience, expiry and token type. It derives permissions from the verified frontend client's `accesstwin-api` roles and checks the realm mapping against the requested organization UUID.

| Role | Scope and capabilities |
| --- | --- |
| Auditor | Organization inventory, graph and risk reads, plus audit-view permission |
| Security analyst | Auditor permissions plus investigation, simulation and recommendation |
| Organization administrator | Analyst permissions plus resource management and approval grants |
| Platform administrator | Organization management in a separate authority, without tenant inventory access |

Permissions are enforced by the API. An approval grant does not provide an execution endpoint. Role changes take effect on token renewal or expiry. See the [authorization matrix](backend/AUTHORIZATION.md).

## Analyst workflow

### Publish and inspect a snapshot

Use the organization UUID from the verified permissions response. In a dedicated backend shell configured for the AccessTwin database, run the dry run first. The CLI prompts for the collector secret. Both commands contact the configured realm.

```powershell
Set-Location backend
$py = '.\.venv\Scripts\python.exe'
$org = [guid](Read-Host 'Authorized organization UUID')
& $py -B -m app.modules.identities.sync --organization $org --dry-run
if ($LASTEXITCODE) { throw 'Review the dry run failure before continuing' }
```

Compare counts and investigate unexpected removals. After review, publish in the same shell.

```powershell
& $py -B -m app.modules.identities.sync --organization $org
```

A per-organization lock serializes publication. Two matching inventory reads precede a transactional insert. The earlier [live PostgreSQL sync](backend/IDENTITY_SYNC.md) recorded 8 humans, 3 service accounts, 13 clients, 4 groups and 49 roles.

Under `/api/v1/organizations/{organization_id}`, use `GET /sync/status` to select a publication. Pin the same `snapshot_id` on inventory, graph, risk and scenario requests. The [graph](backend/GRAPH.md) distinguishes direct grants, inherited grants, nested groups, composites, client ownership and service accounts. Graphs above 5,000 nodes or 20,000 edges are rejected. Inventory search filters the visible server page.

### Review findings and experimental signals

`GET /risks` runs [policy 014.1](backend/RISK_ENGINE.md). R001 flags more than one unapproved privileged role. R002 flags unapproved administrative access for a service account. R003 flags privileged access retained by a disabled identity. R004 identifies conflicting duties. R005 flags more than 15 counted effective roles. Disabled identities are evaluated only for R003.

`GET /risks/hybrid` keeps those findings authoritative and adds graph features and optional novelty scores. Either detector can suggest review. Scores are detector-specific and are not probabilities. Disabled or failed detectors leave rule evidence available. Enabling ML requires reviewed local artifacts and fits estimators at worker startup. See [hybrid setup](backend/HYBRID_RISK.md).

**Synthetic evaluation only.** The [Task 016 experiment](backend/ML_MODELS.md) used 1,288 normal training examples, 300 validation rows and a locked 300-row test split with 24 injected anomalies and 276 normal rows. Seed 16016 produced these held-out results.

| Detector | Detected / 24 | False alerts / 276 | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| All-normal control | 0 | 0 | 0.0000 | 0.0000 | 0.0000 |
| Maximum absolute z-score | 17 | 18 | 0.4857 | 0.7083 | 0.5763 |
| Isolation Forest | 11 | 4 | 0.7333 | 0.4583 | 0.5641 |
| Local Outlier Factor | 17 | 14 | 0.5484 | 0.7083 | 0.6182 |

Isolation Forest missed all five injected machine-admin cases. LOF flagged four of six legitimate administrators. One synthetic split, overlapping feature vectors and small subgroups cannot establish real-world accuracy. These are individual detector benchmarks. The combined advisory has no measured production performance here.

### Compare permission removals

`POST /simulations` evaluates up to eight removals of direct roles, memberships or group roles on a graph copy. It reconstructs inherited grants and reports changed findings and effective roles. Missing declarations leave safety unknown. An explicitly empty list means the identity requires zero roles and can lose all access. The UI requires confirmation for that choice.

`POST /recommendations` evaluates singles and pairs among at most eight eligible edges, up to 36 combinations, and returns at most five ranked proposals. It rejects unknown safety, required-access loss and new findings. Check `search_truncated`. A ranked result does not prove a global minimum. See [simulation semantics](backend/SIMULATION.md).

## Controlled R004 experiment

The operator-confirmed Task 023 run used genuine Keycloak assignments in a disposable realm and a private in-memory SQLite publication. Under policy `014.1`, `alex.reviewer` held both `accesstwin-api` client roles, producing **high-severity R004**. Alex needed `auditor` to keep reviewing access.

| Counterfactual | Observed outcome |
| --- | --- |
| Remove `organization-admin` | Conflict resolved, auditor retained, `declared_access_preserved` |
| Remove `auditor` | Conflict resolved, required role lost, `required_access_lost` |
| Omit requirements | All three candidates rejected for unknown safety |

With auditor declared, **3 evaluated, 2 rejected, 1 accepted**. All A01–A20 checks passed, including unchanged snapshot and Keycloak assignments. The temporary container was removed successfully. This validates the engines on real inventory in isolation. The run did not exercise PostgreSQL publication, the frontend or a live revocation.

To repeat on an approved trusted machine, use the cached Keycloak 26.8.4 image and a free loopback port 18080. The `--run` command starts and provisions a disposable container. See [lab requirements and scoped recovery](scripts/TASK_023A.md).

```powershell
$py = '.\backend\.venv\Scripts\python.exe'
& $py -B scripts\risk_lab.py --check
if ($LASTEXITCODE) { throw 'Preflight failed' }
& $py -B scripts\risk_lab.py --run
```

## Verification

Run from the repository root with existing dependencies. These tests use offline doubles and fixtures. They do not start the lab.

```powershell
& .\backend\.venv\Scripts\python.exe -B -m unittest discover -s scripts -p 'test_*.py'
Push-Location frontend
npm.cmd test
npm.cmd run build
Pop-Location
```

Task 024 passed 48 script tests and 15 frontend tests with no skips or warnings. TypeScript and Vite built successfully. The earlier Task 021 isolated backend run passed 147 tests with two model-related skips and one Starlette TestClient deprecation warning. Backend pytest was not repeated for Task 024. With local selection artifacts present, the frozen hybrid test can fit models. Frontend tests cover helpers and request lifecycles. Browser end-to-end verification remains separate.

## Release limits

- The standard collector targets `accesstwin-demo-tech`. Matching reads cannot guarantee an atomic Keycloak view. Graph evidence alone cannot prove runtime access.
- The application preserves prior publications. Database-level append-only enforcement is pending.
- ML is experimental. The 11-identity demo is below the synthetic 40–60 population range. Missing same-kind peers also limit interpretation.
- Recommendations are bounded and depend on accurate declarations. Remediation is simulation-only. Setup and lab provisioning are separate administrative operations.
- Production hardening remains open, including HTTPS, reverse proxy and callback routing, logout validation, least-privilege database roles and end-to-end testing.

## Reproducing ML artifacts on a fresh clone

The `datasets/` and `experiments/artifacts/` directories are excluded from Git. The backend runs with ML disabled by default (`$env:ACCESSTWIN_HYBRID_ML = '0'`), which keeps deterministic rules (`GET /risks`) and graph features available without any ML artifacts or model fitting.

To regenerate the synthetic Task 015 dataset and Task 016 evaluation artifacts locally from the repository root, use the verified commands from [ML features](backend/ML_FEATURES.md) and [ML models](backend/ML_MODELS.md):

```powershell
Set-Location backend
$py = '.\.venv\Scripts\python.exe'
& $py -B -m app.modules.ml_features.export --seed 15015 --records 2000 --families 20 --anomaly-rate 0.08 --output-name task015
& $py -B -m app.modules.ml_anomaly.experiment --approved-training --seed 16016 --output-name task016
```

To start the API with experimental hybrid ML enabled after regenerating those artifacts, set `$env:ACCESSTWIN_HYBRID_ML = '1'` before launching Uvicorn (see [hybrid setup](backend/HYBRID_RISK.md)).

## AI-assisted development disclosure

AccessTwin 2.0 was designed and directed by its creator, Vijay Nishal Magesh Kumar. AI coding assistants were used to support implementation, documentation, debugging, and test authoring. The creator performed architectural decision-making, system integration, and hands-on verification. Third-party frameworks, libraries, and algorithms remain separately acknowledged in [third-party notices](THIRD_PARTY_NOTICES.md).

## License and security

- **License:** Project-owned source code, documentation, and original assets are licensed under the [MIT License](LICENSE). Third-party dependencies, embedded icon notices, and external container images remain governed by their respective licenses as documented in [third-party notices](THIRD_PARTY_NOTICES.md).
- **Security:** See the [security policy](SECURITY.md) for supported MVP scope and responsible vulnerability reporting guidance.
