# Task 014 — Rule-based access review

## What the assessment means

The endpoint evaluates one published [identity snapshot](IDENTITY_SYNC.md) with a versioned, server-owned policy. A finding describes assigned roles that merit review. It cannot establish application activity, token contents, actual use, a breach or business necessity. No finding means no enabled rule matched the recorded evidence. It does not certify that the identity is safe.

The initial policy **014.1** is a configurable demonstration baseline. Its thresholds and conflict pair are design choices for review, without statistical calibration or a claim that an organization has adopted them.

## Data flow

1. The FastAPI route in `app/modules/risk_analysis/api.py` requires the existing `risks.view` permission. The verified issuer mapping and organization path must agree. The dependency supplies the authorized UUID and sets `Cache-Control: no-store`.
2. The existing [graph projection](GRAPH.md) reads the latest published snapshot or a requested UUID through the request's database session. It constrains every query by organization and snapshot. Exact role and client names are kept separately from sanitized display labels within the projection. They are never added to the graph JSON as new attributes.
3. `engine.py` uses Task 013's `build_graph` and its NetworkX MultiDiGraph. Incoming `owns_role` edges identify client roles. Roles with no owner are realm roles. Duplicate qualified names or ambiguous owners invalidate the assessment.
4. Only outgoing `direct_role` and `inherited_role` assignment edges contribute to effective role counts. The engine combines the flags for each stable role ID. Group membership, role composition and graph reachability do not manufacture assignments. An inherited flag cannot identify a particular inheritance path.
5. `rules.py` evaluates the predicates below. `schemas.py` defines the Pydantic response. Results are computed on demand, with no persistence, Keycloak requests, write operations, ML models or numerical risk scores.

## Default policy

All five rules are enabled. The enabled-identity rules apply to humans and machines unless otherwise indicated. Disabled identities enter only R003 to distinguish latent grants from active-account review. An enabled flag alone does not establish activity.

| Rule | Match | Severity | Evidence |
| --- | --- | --- | --- |
| R001 | More than **1** distinct privileged role without a matching approval | high | Unapproved privileged roles and limit |
| R002 | A machine has **at least 1** unapproved role in the administrative list | high | Unapproved roles and linked service client ID |
| R003 | A disabled identity retains **at least 1** privileged role, including approved grants | medium | Enabled state, retained roles and approval status |
| R004 | Both roles of a configured separation-of-duties pair are assigned | high | One finding per matching pair, including both grants |
| R005 | More than **15** distinct effective roles after volume exclusions | medium | Counted roles and limit |

The limits are inclusive maxima. One unapproved grant by itself does not trigger R001, and 15 effective roles do not trigger R005. The same grant can legitimately support different rules. For example, a machine with two unapproved administrative roles matches R001 and R002.

### Exact role matching

A policy reference is a case-sensitive pair of client identifier and role name within the assessed organization's realm. The client identifier is the public Keycloak clientId recorded by synchronization. A null client denotes a realm role. No substring, wildcard or case folding is used. The initial privileged list contains only the following client roles.

| Client | Exact role names |
| --- | --- |
| `accesstwin-api` | `organization-admin` |
| `realm-management` | `realm-admin`, `manage-users`, `manage-clients`, `manage-realm`, `impersonation` |

No realm-level grants are privileged by default. A realm role named `organization-admin` or a similarly named role on another client cannot match the AccessTwin client role. A new role remains unclassified until policy explicitly includes it.

The read-only `accesstwin-sync` client's view and query grants are outside this list. The account has no blanket exemption. An actual administrative assignment would be reviewed by the same rules as other machine grants.

The R004 demonstration pair is `accesstwin-api/organization-admin` with `accesstwin-api/auditor`. It tests independent administration and oversight. The engine does not infer that an administrator holds the auditor role merely because the application grants overlapping permissions.

### Configuration and exceptions

Edit the server-side `Policy` in `app/modules/risk_analysis/policy.py` through normal code review. The route uses `DEFAULT_POLICY`. The API accepts no policy overrides. For offline evaluation, pass an explicit policy to `assess(projection, policy)`. Bump the policy version whenever decision semantics change. A historical snapshot is evaluated with the current policy unless a different policy is supplied offline.

- `enabled` selects rule IDs. `severities` specifies exactly one high, medium or low severity per rule.
- `privileged` defines exact administrative roles. `max_unapproved_privileged` and `max_effective_roles` accept nonnegative integers.
- `approvals` defaults to empty. An approval requires an organization UUID, a type-qualified identity ID and an exact privileged role. It suppresses that grant for R001 and R002 only. Approval is an explicit policy entry, not a live approval workflow.
- `conflicts` contains unordered pairs of different qualified roles. An individual role approval cannot waive an R004 conflict.
- `volume_exclusions` defaults to empty. These exact references affect only R005. All other roles count once, including approved privileges and built-in roles.

Example for a synthetic offline assessment:

~~~python
from uuid import UUID
from app.modules.risk_analysis.policy import ADMIN, Approval, Policy, RoleRef

review_policy = Policy(
    version="example.1",
    max_unapproved_privileged=0,
    max_effective_roles=12,
    approvals=frozenset({
        Approval(organization_id=UUID(int=1), identity_id="human:example", role=ADMIN)
    }),
    volume_exclusions=frozenset({RoleRef(client=None, name="example-baseline")}),
)
~~~

## API contract

`GET /api/v1/organizations/{organization_id}/risks` uses the latest successful snapshot. Supply `?snapshot_id={uuid}` to pin an earlier version. The current organization administrator, security analyst and auditor grants include `risks.view`. Possessing only `identities.view` is insufficient.

| Response field | Meaning |
| --- | --- |
| organization_id, snapshot_id | Authorized organization and selected publication |
| policy_version | Applied policy revision |
| evaluated_rules | Enabled rules in rule ID order, including rules with no findings |
| severity_counts | Counts of findings for high, medium and low, including zeros |
| findings | Deterministic list ordered by qualified identity ID, rule and configured conflict order |

Each finding carries `finding_id`, `rule_id`, `identity_id`, `identity_type`, `severity`, `explanation`, `recommended_action`, `evidence`, `organization_id`, `snapshot_id` and `policy_version`. The UUIDv5 identifier is scoped by organization, snapshot, identity, rule and policy version. R004 also includes the sorted conflicting role IDs. IDs are stable for repeated assessment of the same inputs. They intentionally change across publications or policy versions.

Evidence contains `enabled`, `service_client_id`, `roles`, `count` and an optional threshold `limit`. Count is the number of roles supporting that particular finding. Each role carries the graph role ID, realm or client scope, graph client ID and public client label when applicable, role label, direct and inherited flags, and privilege status (approved, unapproved or unclassified). Both assignment flags may be true. The public labels use graph sanitization. Identity display labels, provider payloads and authentication material are omitted.

| HTTP | Meaning |
| --- | --- |
| 200 | Complete assessment, including empty findings for an empty publication |
| 401 / 403 | Authentication required or access denied |
| 404 | Missing publication or requested snapshot outside the authorized inventory |
| 409 | Inconsistent snapshot or ambiguous role evidence |
| 413 | Existing graph limit exceeded (5,000 nodes or 20,000 edges) |
| 422 | Malformed UUID |
| 503 | Database or graph engine unavailable |

Assessments are bounded by the graph limits and returned without pagination. Treat the responses as sensitive. Role names can change across snapshots, so review policy references after provider changes. The engine cannot recover evidence missing from a published snapshot.

## Offline verification

Run from the repository root with the existing Python 3.12 environment.

~~~powershell
python -B -m unittest discover -s scripts -p 'test_*.py'
Set-Location backend
$py = '.\.venv\Scripts\python.exe'
& $py -B -m pytest -p no:cacheprovider --capture=sys -q tests/test_risk.py
& $py -B -m pytest -p no:cacheprovider --capture=sys -q -rs
~~~

The synthetic fixtures include a read-only collector, another service account, qualified name collisions, disabled and enabled users, dual assignment flags, conflict pairs, threshold boundaries and overlapping tenant-local IDs. Authorization coverage uses the existing synthetic JWT fixture. No changes to the live demo are required.
