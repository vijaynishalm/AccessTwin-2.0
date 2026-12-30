# Task 012 · AccessTwin Demo Tech identity inventory

## Manual Keycloak setup

An authorized operator performs setup once in **accesstwin-demo-tech**. Never use a master account, the provisioning client or an administrator token for the collector. No provisioning script changes are required.

1. Under Clients create an OpenID Connect client with client ID `accesstwin-sync`. Enable Client authentication and Service accounts roles. Use client ID and secret authentication. Disable standard flow, implicit flow, direct access grants, device flow, CIBA, token exchange and authorization services. Leave redirect URIs and web origins empty.
2. Under Service accounts roles assign only these **client roles** from this realm's `realm-management` client.

| Direct grant | Used for |
| --- | --- |
| view-users | Users, groups, membership and role mappings |
| view-clients | Clients, service account users and client roles |
| view-realm | Realm roles and composite role visibility |

3. In Client scopes open the dedicated scope for accesstwin-sync. Under Scope turn Full scope allowed off. Assign the same three realm-management roles to that scope. Retain the built-in roles client scope with the client roles and audience resolve mappers. Remove unrelated scopes and avoid additional group, fine-grained administration or inherited management grants. Never grant realm-admin, manage roles, impersonation or secret access. Keycloak automatically includes query-clients, query-users and query-groups through the view roles. No separate query grants are needed.
4. Use standard signed RS256 access tokens with Bearer type, authorized party accesstwin-sync and realm-management audience. The CLI checks the realm public signing key, issuer, expiry, audience and management role allowlist before inventory reads. Do not use lightweight tokens missing these fields. A 403 should prompt a review of grants, scope mappings and mapper configuration. Do not elevate to realm-admin.
5. Keep the dedicated credential in an approved secret manager. Supply it only at the CLI's masked prompt. Never place it in shell history, files, application settings, screenshots or debug logs. Rotate it through the approved operator process.

See the [Keycloak service account guide](https://www.keycloak.org/docs/latest/server_admin/index.html#_service_accounts), [26.8.4 query role inheritance](https://github.com/keycloak/keycloak/blob/26.8.4/services/src/main/java/org/keycloak/services/managers/RealmManager.java#L257-L265) and [Admin REST reference](https://www.keycloak.org/docs-api/latest/rest-api/index.html).

**Required for Keycloak 26.8.4.** Under **Clients → accesstwin-sync → Client scopes**, assign the built-in `kc-admin-api` client scope as **Default**. Live verification in `accesstwin-demo-tech` confirmed that this assignment prevents HTTP 401 responses from the Keycloak Admin REST API.

## Verified live inventory

The successful AccessTwin Demo Tech synchronization published **11 identities** (8 humans and 3 service accounts), **13 clients**, **4 groups** and **49 roles**.

## Manual PowerShell verification

Start at the repository root. These checks are offline. The backend uses its existing Python 3.12 virtual environment.

~~~powershell
python -B -m unittest discover -s scripts -p 'test_*.py'
Set-Location backend
$py = '.\.venv\Scripts\python.exe'
& $py -B -m pytest -p no:cacheprovider --capture=sys -q
& $py -B -m alembic upgrade 0001_organizations:0002_identity_snapshots --sql
& $py -B -m alembic downgrade 0002_identity_snapshots:0001_organizations --sql
~~~

**Stop for human approval before live operations.** Confirm the target is the AccessTwin application database on 127.0.0.1 port 5433, user accesstwin_app, with a verified backup and revision 0001_organizations. Use the existing process-only ACCESSTWIN_DB_PASSWORD configuration from the approved credential provider. Never load a dotenv file. Confirm AccessTwin Demo Tech is already onboarded and obtain its UUID from the authorized /api/v1/auth/permissions response. Do not use a Keycloak database connection.

~~~powershell
& $py -m alembic current
# After approval and revision review
& $py -m alembic upgrade 0002_identity_snapshots
if ($LASTEXITCODE -ne 0) { throw 'Migration failed' }
& $py -m alembic current
$org = [guid](Read-Host 'AccessTwin Demo Tech organization UUID')
# Requires approval for live Keycloak reads, even in dry-run mode
& $py -m app.modules.identities.sync --organization $org --dry-run
if ($LASTEXITCODE -ne 0) { throw 'Review dry-run failure' }
~~~

Compare counts with the realm inventory, including built-in clients, roles and the collector service account. Confirm that human and service counts are separate. After approval to publish, run the next command manually.

~~~powershell
& $py -m app.modules.identities.sync --organization $org
if ($LASTEXITCODE -ne 0) { throw 'Review sync failure' }
~~~

A removal warning includes the previous snapshot UUID and affected table. Investigate reduced visibility or changed configuration first. For confirmed legitimate removals or changed edges only, add `--allow-removals <previous-snapshot-uuid>` to the dry run and then the approved publish command. This acknowledges **all** removals against that version, including changes to direct or inherited flags. It cannot bypass validation or two-pass comparison. The acknowledgment expires on publication.

For rollback, only after separate approval and archival, `& $py -m alembic downgrade 0001_organizations` drops all nine inventory tables and all snapshot history. The organizations table remains.

## Identity labels

Revision 0002 includes nullable `sync_identities.display_label` (255 characters). Use the stable ID for joins. Human labels default to that ID. Service labels use the linked application's public Keycloak clientId, such as `accesstwin-sync`, regardless of the username option.

Only for the fictional accesstwin-demo-tech realm, add `--demo-usernames` to each approved command that should use human login handles. For example, after live-read approval:

~~~powershell
& $py -m app.modules.identities.sync --organization $org --dry-run --demo-usernames
~~~

Keep the flag on the approved publish command to retain those labels. Only fictional handles starting with an ASCII letter and containing letters, digits, dots, underscores or hyphens are eligible. Missing, oversized, email-style, phone-style or whitespace-containing values fall back to the ID. No extra profile lookup is made. Never enable this for real people. Disabling the option affects future snapshots only. Label changes do not require removal acknowledgment, though both reads within a run must still agree.

## Read API

Use an existing authenticated **human** workflow with identities.view. The service token is exclusively for Keycloak. All routes are GET under `/api/v1/organizations/{organization_id}`. The existing require_organization dependency resolves the verified issuer and checks the UUID and permission. Responses use Cache-Control no-store. Missing authentication should give 401, a foreign UUID or insufficient permission 403.

| Suffix | Items |
| --- | --- |
| /sync/status | Successful snapshot history, newest first, with IDs, timestamps and counts |
| /identities | Keycloak ID, enabled state, nullable display_label and nullable service_client_id |
| /groups | Group ID, name and nullable parent_id |
| /roles | Role ID, name and client_id, null for realm roles |
| /clients | Internal client ID and public client identifier as name |

Use offset (0–10000000) and limit (1–200, default 50). Lists return items and has_more. Inventory defaults to the latest published version and returns snapshot_id. Pin that UUID on subsequent requests. An unknown or foreign snapshot returns 404. Before first publication the pages are empty. Failed attempts and ongoing runs do not appear in status. Check CLI exit code and sanitized output for failures.

PowerShell 7 example with the existing API running locally. Use a short-lived human access token from an approved interactive login only. Avoid transcription, verbose tracing and token output.

~~~powershell
$base = "http://127.0.0.1:8000/api/v1/organizations/$org"
$token = Read-Host 'Human API bearer token' -AsSecureString
try {
    $auth = @{ Authentication = 'Bearer'; Token = $token; AllowUnencryptedAuthentication = $true; MaximumRedirection = 0 }
    $status = Invoke-RestMethod "$base/sync/status?limit=1" @auth
    $sid = $status.items[0].snapshot_id
    if (-not $sid) { throw 'No snapshot published' }
    $status.items | Format-Table
    foreach ($resource in 'identities','groups','roles','clients') {
        $offset = 0
        do {
            $page = Invoke-RestMethod "$base/${resource}?snapshot_id=$sid&offset=$offset&limit=100" @auth
            $offset += $page.items.Count
        } while ($page.has_more)
        Write-Output "$resource $offset"
    }
} finally {
    Remove-Variable auth -ErrorAction SilentlyContinue
    $token.Dispose()
    Remove-Variable token
}
~~~

Compare identities with humans plus services and other resources with their status totals. Repeat an approved run and verify a new version appears while earlier pages remain readable.

## Architecture and limits

- `app/modules/identities/connector.py` pins the local development Keycloak origin to 127.0.0.1 port 8080. Only the realm client-credentials exchange uses POST. Public signing keys and allowlisted inventory paths use GET. No redirects, proxies, cookies or token persistence. Plain HTTP is restricted to trusted loopback development. Use verified TLS and a reviewed issuer configuration before remote deployment.
- The socket timeout is 10 seconds per blocking operation. Requests start within a 30-minute collection window. Transient transport failures and 429/502/503/504 get up to two retries after 0.5 and 1 second. One 401 refresh is allowed per read. Responses are limited to 8 MiB. Lists fetch up to 100 rows per page until empty with a 100000-row per-list ceiling. Role mappings are a single bounded representation per principal. IDs accept letters, digits, underscore, colon and hyphen up to 255 ASCII characters.
- `inventory.py` reads unfiltered brief users and resolves each service-account-enabled client via service-account-user. Identity projection retains IDs, enabled state and the display label described above. The Admin API can return incidental profile and client metadata even in minimal representations. The connector discards those fields, never calls credential endpoints and relies on Keycloak's read-only client masking. Keep the operator configuration minimal. See [user search behavior](https://github.com/keycloak/keycloak/blob/26.8.4/services/src/main/java/org/keycloak/services/resources/admin/UsersResource.java) and [client masking](https://github.com/keycloak/keycloak/blob/26.8.4/services/src/main/java/org/keycloak/services/resources/admin/ClientsResource.java#L126-L130).
- Groups are traversed breadth first. Direct user and group role mappings are read separately. For each identity, ancestor groups, group grants and recursive composites contribute inherited roles. Every identity-role row is effective in this graph. Both flags can be true. This models role membership, including disabled identities, without predicting token scope, runtime decisions, fine-grained policies or AccessTwin RBAC.
- `sync.py` takes a transaction-scoped PostgreSQL advisory lock per organization and a shared lock on its realm mapping before HTTP. Dry runs acquire the same locks without writes. Counts for users and groups, unique IDs, known references, acyclic roles, two matching projections and prior graph checks guard publication. A full transaction inserts a new snapshot plus nodes and edges. Failure rolls back all inserts. Existing versions are retained indefinitely. No scheduler, background job or write route exists.
- The Admin API provides no atomic realm-wide read. Two identical filtered responses can still hide data, especially at first import. Verify counts independently and avoid concurrent realm edits. This demo requires at least one human, a sync service account and both realm and client roles. Unsupported IDs, hidden groups, partial visibility or large responses can abort a run. Two passes and per-principal calls consume memory and hold a database transaction open. Review server timeouts, storage growth and retention before scaling.
- `models.py` and revision `0002_identity_snapshots` define identity_snapshots, sync_clients, sync_identities, sync_groups, sync_roles, sync_memberships, sync_group_roles, sync_composites and sync_identity_roles. Every node key includes organization UUID, snapshot UUID and Keycloak ID. Every edge key includes both scope fields and both endpoints. Composite foreign keys prevent mixing scopes. The service client link is unique per snapshot. The latest-history index supports tenant reads. No graph data changes application permissions.
