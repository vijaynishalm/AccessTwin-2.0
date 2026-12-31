# Task 023A | Disposable R004 lab

Alex reviews administrator activity. Giving Alex both auditor and organization-admin
on accesstwin-api lets one person hold conflicting duties. Removing either grant
should resolve the conflict, but only removing administrator lets Alex keep auditing.
This demo checks the actual recommendation against that business requirement.

## Recorded live experiment (Task 023)

The operator reported a successful run using actual Keycloak-derived relationships.
Policy `014.1` raised high-severity `R004` for `alex.reviewer`. Alex required
`auditor`. Removing `organization-admin` resolved the conflict with
`declared_access_preserved`. Removing `auditor` also resolved the conflict but
returned `required_access_lost`.

The search evaluated three candidates, rejected two and accepted one. With
requirements undeclared it rejected all three. All A01–A20 assertions passed,
including the unchanged snapshot and Keycloak assignments. The temporary lab
container was removed successfully.

This measured the engine on a real disposable realm with SQLite in memory.
It did not exercise the normal PostgreSQL sync, browser integration, model
accuracy or an actual revocation. Task 024 reused this record without rerunning
the container. Offline fixtures are separate regression evidence.

## Commands (Windows PowerShell, repository root)

Use the existing backend environment. No dotenv, user passwords, API tokens, image
pulls, migrations, or model assets are needed. Run with a trusted local Docker
daemon and trusted repository checkout. Use a private workstation. Do not enable
Docker debug tracing, HTTP tracing or process memory dumps.

```powershell
Set-Location 'C:\Users\Admin\Projects\AccessTwin-2.0'
$py = '.\backend\.venv\Scripts\python.exe'
& $py -B scripts\risk_lab.py --check
if ($LASTEXITCODE -ne 0) { throw 'Preflight failed' }
& $py -B -m unittest discover -s scripts -p 'test_*.py'
if ($LASTEXITCODE -ne 0) { throw 'Offline checks failed' }
```

Check only queries local resources, tests binding the loopback port without
listening and inspects Docker metadata. Minimum available host RAM 2048 MiB,
workspace disk 500 MiB, Docker total RAM 2048 MiB. This does not measure free
space inside the Docker Desktop VM. The container limit is 1536 MiB, including
two tmpfs mounts capped at 128 MiB each. No shared volumes. Tests use synthetic
Admin REST responses and never invoke Docker or live Keycloak.

### Repeat the controlled live run after approval

```powershell
& $py -B scripts\risk_lab.py --run
if ($LASTEXITCODE -ne 0) { throw 'Lab verification or cleanup failed' }
```

The run repeats preflight. Record the non-secret 32-character run ID printed
before creation. Expect a final JSON summary only if all assertions succeed.
It includes the real finding UUID, rule, policy, proposed change and measured
counts. Infrastructure failures and contract drift stop the run. No retry with
broader permissions or alternate endpoints. Cleanup runs on normal completion,
failure or handled interruption. A fresh run produces fresh IDs.

### Recovery after interruption

If removal was not confirmed, supply only the run ID printed for that lab.
```powershell
$runId = Read-Host 'Task 023A run ID'
& $py -B scripts\risk_lab.py --cleanup $runId
if ($LASTEXITCODE -ne 0) { throw 'Stop and check lab ownership manually' }
```

Cleanup resolves only accesstwin-task023-<run ID>, checks the name, full ID,
ownership label, local image ID, network mode, host bindings, logging and
privileges, and removes that exact container ID. If the cached tag changed,
the Docker context changed or checks fail, stop for review. No global prune,
volume deletion, realm deletion, SQL cleanup or source deletion. The scripts
and cached image remain available. No generated files are needed.

## Isolation and credentials

* The Docker image is quay.io/keycloak/keycloak:26.8.4. Creation uses the
  locally resolved immutable ID and --pull=never. Only local named-pipe or
  Unix-socket contexts are allowed. Port 8080 in the disposable container
  is published only at 127.0.0.1:18080. No existing Compose services are used.
* A fresh random bootstrap password enters bash via Docker stdin without a TTY.
  The shell exports it only inside the running process. Docker command lines and
  saved configuration contain no password values. The collector gets a separate
  freshly generated secret over loopback. Keycloak uses dev-mem, Docker logging
  is disabled, core dumps disabled, and the runner prints no payloads, tokens,
  credentials or raw exceptions. Alex has no login password. No secret is read
  from the existing environment. The lab is ephemeral, not a hostile-host
  sandbox. Privileged host/Docker users can inspect live memory and processes.
  Loopback publication restricts host ports, but does not isolate the container
  from trusted Docker bridge peers. Use no untrusted peer containers.
* Master access is confined to disposable bootstrap administration. The only
  realm created is accesstwin-risk-lab. The collector uses client credentials,
  roles and kc-admin-api default scopes, full scope disabled, and only the
  realm-management view-users, view-clients and view-realm grants and scopes.
  Admin privileges are never passed to inventory collection.
* Before every HTTP operation the runner checks the allowed realm/path and the
  actual Docker container identity and loopback mapping. The private collector
  repeats the container guard on each connection including retries. HTTP uses
  a fixed address without proxies or redirects. A process audit hook blocks
  other Python socket destinations, disk-backed SQLite, and ML imports. Local
  Docker CLI operations use a separate process. The runner does not start
  AccessTwin, open PostgreSQL or invoke the production sync CLI.

## Adapter boundaries

risk_lab.py reads the trusted connector.py into an in-memory private module.
Exactly three literal substitutions change the realm, connection port and
expected issuer port. A guarded HTTPConnection factory wraps only that module.
The original imported connector stays unchanged. The normal JWT verifier,
audience and grant checks, resource allowlist, pagination and collection logic
remain active. No source copy is written. Human labels remain pseudonymous.
The runner resolves Alex's actual UUID using an exact lab-only username lookup.

risk_lab_analysis.py compares two collect() results using the production
signatures helper. It generates fresh organization and snapshot UUIDs, inserts
the collected records using the backend ORM tables and validates every row.
The SQLite adapter uses one in-memory database with foreign keys enabled and
one writer. It replaces PostgreSQL advisory locks and historical removal review
only for this empty, single-publication lab. It exercises the real load(),
assess(), Scenario.simulate() and Scenario.recommend() functions. This is an
engine demonstration. It does not test the UI, production PostgreSQL transaction
semantics, API bearer authentication or a real employee's login.

## Acceptance criteria

| ID | Required evidence |
|---|---|
| A01 | Collector and provisioning paths limited to lab and bootstrap endpoints |
| A02 | Only 127.0.0.1:18080 with verified Docker binding |
| A03 | Exact enabled human alex.reviewer |
| A04 | Both roles owned by accesstwin-api |
| A05 | Both direct assignments present |
| A06 | No inherited alternative for either role |
| A07 | Two complete equal reads with no duplicate rows |
| A08 | Scoped published snapshot matches every inventory row |
| A09 | One genuine high R004 for Alex with both roles in evidence |
| A10 | Administrator removal resolves that finding without new findings |
| A11 | Auditor preserved and no declared loss |
| A12 | Auditor removal resolves conflict but loses required access |
| A13 | Nonempty untruncated recommendation result |
| A14 | Only administrator removal accepted, 3 evaluated, 2 rejected for loss |
| A15 | Recommendation preserves auditor with known declared safety |
| A16 | Original conflict resolved and no findings introduced |
| A17 | Graph, all SQLite rows and reassessed findings unchanged |
| A18 | Third full Keycloak read matches baseline after simulations |
| A19 | No hybrid or ML module loaded, no training |
| A20 | Lab-owned container, guarded destinations and private memory database |

The additional missing-requirements check sends an empty mapping. The simulation
must report unknown and all three candidates must be rejected for unknown safety.
The explicit declaration in the positive case always contains the real auditor
role ID. Neither simulation nor recommendation writes assignments to Keycloak.
