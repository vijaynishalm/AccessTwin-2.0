# Task 018 · Counterfactual permission simulation

These POST requests carry read-only JSON queries. They never modify a snapshot,
contact the provider, approve or execute remediation. Both routes use the existing
bearer authentication, organization guard and published [graph](GRAPH.md) loader.

| Path under `/api/v1/organizations/{organization_id}` | Required permissions |
| --- | --- |
| POST `/simulations` | `risks.view` and `simulations.run` |
| POST `/recommendations` | `risks.view` and `remediation.recommend` |

Use the optional query parameter `snapshot_id` (UUID) to pin a published snapshot.
Otherwise the latest eligible snapshot is selected. Use the same ID for comparisons.
All graph keys are local to the selected organization and snapshot.

## Simulation request

```json
{
  "changes": [
    {"source":"machine:bot","target":"group:one","relationship":"member_of"}
  ],
  "required": {
    "machine:bot": [],
    "human:one": ["role:parent", "role:one"]
  }
}
```

Each change removes an existing edge. Supported triples are human or machine
to role (`direct_role`), human or machine to group (`member_of`), and group to
role (`group_role`). Submit 1–8 distinct changes. All are simulated together.

The optional `required` map accepts up to 64 identities with up to 64 role keys
each. A key has a type prefix, colon, and 1–255 ASCII letters, digits, underscores,
colons or hyphens. Extra request fields are rejected. Limits apply to parsed fields,
with no additional raw byte limit in this router. The loader permits 5,000 nodes
and 20,000 edges.

Only declare effective roles known to be necessary. An explicit empty list
declares no required roles for that identity. Omission means unknown. The API
rejects requirements already missing at baseline. No policy, risk label or
model is used to guess business needs.

HTTP 200 includes organization, snapshot, policy version, before_count and
`result`. Each result contains changes, affected identities with removed and
preserved effective roles and required_lost (null when undeclared), resolved
and introduced Task 014 findings with severity and evidence, and remaining_count
(the total after simulation). Affected includes everyone whose grant path
changes, even if another path preserves every role. An unused group grant can
have zero affected identities. Safety is required_access_lost if any declared
role is lost, unknown if coverage is incomplete or nobody is affected, and
declared_access_preserved otherwise. Preservation covers only declared roles.
A simulation can show unsafe outcomes for review.

## Recommendation request

```json
{
  "identity_id": "machine:bot",
  "required": {"machine:bot": [], "human:one": ["role:parent","role:one"]}
}
```

The response shares the simulation scope and before_count. It includes identity_id,
eligible_edges, evaluated, search_truncated, rejected_required, rejected_unknown,
safety_unknown and an ordered recommendations array of up to five simulation
results. Inspect affected identities other than identity_id for collateral impact.
Missing target requirements or candidates rejected for unknown coverage set
safety_unknown. A candidate with a known loss is counted as rejected_required
even if another declaration is missing. An empty array makes no claim that a
safe change exists or that the search was exhaustive.

1. Find removable edges on grant paths from the target to roles cited by its
   findings. Consider identity-specific changes before shared grants, with
   lexical edge ordering. Keep eight edges, reporting truncation if more exist.
2. Evaluate singles and unordered pairs (at most 36 trials). Larger plans are
   outside the search even when search_truncated is false.
3. Require complete declared-access preservation for all affected identities,
   at least one target finding resolved and no new findings. Discard pairs
   whose resolutions are already covered by an accepted constituent single.
4. Rank by most total findings resolved, fewest affected identities, fewest
   changes, fewest effective roles lost, then lexical edges. This is a bounded
   search with no global optimality guarantee.

## Evidence and abstention

The simulator builds a private NetworkX multigraph. It separates published
inherited edges from base assignments, rejects cycles, walks memberships up
the parent hierarchy, collects group grants and reuses Task 012 composite
expansion. Direct grants can independently be inherited. Exact equality of
reconstructed and recorded inherited sets is checked for every identity,
including identities outside the requested target. Direct assignments are the
snapshot's primary evidence. Missing grants absent from both source and derived
records cannot be detected without external evidence.

Every trial starts with a fresh graph copy. It recomputes all inherited edges
and feeds a new projection to the same [deterministic rules](RISK_ENGINE.md).
Stable finding IDs distinguish resolution from evidence changes. Removing
access under current rules is monotonic, so introduced is normally empty.

| HTTP status | Meaning |
| --- | --- |
| 401 / 403 | Missing or invalid authentication / wrong organization or missing permission |
| 404 | No eligible snapshot in this organization |
| 409 | Abstain due to inconsistent snapshot, cycle, ambiguous roles or reconstruction mismatch |
| 413 | Snapshot exceeds graph bounds |
| 422 | Invalid request, nonexistent edge or identity, or unmet baseline requirement |
| 503 | NetworkX unavailable |

## Offline demonstration

The examples above use the synthetic fixture in `tests/test_simulation.py`.
The disabled machine and a human belong to a subgroup whose parent grants
a composite bundle containing organization-admin. The human also holds that
child directly.

* Removing only the machine membership resolves R003 while preserving the
  human's bundle. This is eligible under the example declarations.
* Replace changes with
  `[{"source":"group:root","target":"role:parent","relationship":"group_role"}]`.
  The human retains the direct child but loses the required bundle. The engine
  rejects this recommendation even though it resolves R003.
* Omit required to see unknown safety and no recommendations.

From the repository root in PowerShell, run the demonstration and full regressions
with the existing backend environment.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests/test_simulation.py
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --tb=short -rs
```
