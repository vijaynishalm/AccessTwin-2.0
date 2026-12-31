# Security Policy

## Supported Versions

| Version | Status | Scope |
| --- | --- | --- |
| `v2.0.0-mvp.1` | Current MVP | Local development and portfolio demonstration |

AccessTwin 2.0 is currently a local MVP. No older versions are maintained.

## Reporting a Vulnerability

**Do not submit sensitive security details, credentials, tokens, or exploit payloads in public GitHub issues or pull requests.**

If you discover a security issue in AccessTwin 2.0:

1. Use **GitHub Private Vulnerability Reporting** on the repository's **Security** tab (if Private Vulnerability Reporting is enabled on the repository).
2. Include a clear description of the affected component, reproduction steps using synthetic or non-sensitive data, and potential impact.
3. Wait for maintainer review before disclosing details publicly.

No guaranteed response-time SLA is offered for this MVP repository.

## Known MVP Limitations and Scope

Please note the following documented boundaries before evaluating security findings:

- **Local development target:** The MVP is configured for trusted local development (`http://localhost:5173`, `http://127.0.0.1:8000`, `http://localhost:8080`) and is not hardened for internet-facing production deployment.
- **Open hardening items:** HTTPS/TLS termination, reverse proxy header validation, production CORS/callback hardening, database append-only enforcement, and least-privilege runtime DB roles remain open work (see [ROADMAP.md](docs/ROADMAP.md)).
- **Read-only collector & simulation-only remediation:** AccessTwin never writes changes back to Keycloak and exposes no remediation execution endpoint.
- **Experimental ML advisory:** Anomaly detection models (`ACCESSTWIN_HYBRID_ML`) are experimental, evaluated only on synthetic data, and disabled by default (`ACCESSTWIN_HYBRID_ML=0`).
