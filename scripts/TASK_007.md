# Task 007 | Keycloak demo identities

Run from Windows PowerShell with Python 3.12. No third-party packages are required.

```powershell
Set-Location 'C:\Users\Admin\Projects\AccessTwin-2.0'
python -B -m unittest discover -s scripts -p test_provision_keycloak.py -v
```

Tests use an in-memory API and mocked HTTP. The following commands contact Keycloak 26.8.4 at http://127.0.0.1:8080 (localhost). Use only on a trusted local machine. The enterprise realm accesstwin-demo-tech must already exist.

## Preview

```powershell
python -B scripts/provision_keycloak.py --dry-run
```

Enter the master administrator username and masked password at the terminal. The master admin-cli client must accept password grants and the operator must be authorized to manage the target realm's users, groups, clients, roles and mappings. The script reads no environment files. Preview requests a token and reads current state without writing realm configuration. Authentication can create sessions and audit events.

## Apply and verify

After reviewing the preview, run the first command to apply and the second to verify zero planned changes. Each invocation prompts separately.

```powershell
python -B scripts/provision_keycloak.py
python -B scripts/provision_keycloak.py --dry-run
```

Each person receives their department group and one realm role formed from the lowercase department and either -employee or -manager. Usernames use lowercase first.last with email addresses under example.invalid. Accounts are enabled without credentials. Arrange individual credential enrollment separately for interactive login.

| Group | Employee | Manager |
|---|---|---|
| Engineering | Mira Patel | Jon Bell |
| Finance | Lina Chen | Dev Rao |
| HR | Nora Reed | Sam Diaz |
| IT | Asha Bose | Leo Park |

| Bearer-only resource client | Available client roles | Service account | Assigned and scoped role |
|---|---|---|---|
| at-builds | build-read, build-submit | ci-bot | build-submit |
| at-metrics | metrics-read, metrics-write | monitor-bot | metrics-read |

Keycloak generates confidential client credentials. The script never displays or rotates them. Both bots disable full scope and interactive flows. No administrative roles are granted. Review inherited realm defaults, client scopes and any pre-existing permissions before use. The script checks direct bot grants and scope mappings on the designated resource only. It does not audit effective access or validate issued tokens.

## Recovery

A nonzero exit indicates failure. Check credentials and token expiry for HTTP 401, administrative permissions for 403 and the realm or resource for 404. For 409, check for concurrent changes or name collisions. Review existing objects before retrying. Use a dedicated demo realm with unique names and fewer than 1,000 matching search results or memberships per lookup.

Matching groups and simple roles are reused. Clients must match the Task 007 description and settings. Conflicting employee attributes or composite roles stop execution. Changes are additive and sequential. Earlier successful writes remain after failure. Resolve the cause and rerun preview before applying again. No automatic deletion or rollback is provided.
