# AccessTwin authorization

## Trust boundaries

Authentication uses the existing issuer allowlist, issuer-specific keys, RS256 and
audience validation. The identity key is (iss, sub). GET /api/v1/auth/me still
returns only those fields. Roles are parsed after verification. Only access tokens
with azp equal to accesstwin-frontend can confer permissions. Other authenticated
clients receive no grants. Keep the backend audience set to accesstwin-api.

Only resource_access.accesstwin-api.roles is read. Missing, malformed or unknown
entries invalidate the entire application role set. Realm roles, groups, other
clients and user-supplied organization identifiers confer no rights. Valid grants
combine by union within the authority's scope. There are no implicit grants.

| Role | Scope | Effective permissions |
|---|---|---|
| auditor | Own organization | identities.view, risks.view, audit.view |
| security-analyst | Own organization | All auditor permissions plus risks.investigate, simulations.run, remediation.recommend |
| organization-admin | Own organization | All analyst permissions plus resources.manage, remediation.approve |
| platform-admin | Dedicated platform authority only | organizations.manage |

Resources exclude role assignment and platform administration. No role grants
remediation execution. The verification routes perform no business operations.

The single configured Keycloak base URL plus the exact trusted realm identifies
the issuer. Each authorization request looks up the realm in the application
database using the existing unique organizations.keycloak_realm. An enterprise
realm must have a row. A platform realm must have none. Never reuse realm names
across tenants or change the issuer base without reviewing every mapping and
invalidating outstanding tokens. Treat realm administrators and signing keys as
trusted within that realm. Token role changes take effect on token renewal or
expiry. No online revocation check is performed.

For new synchronous routes use Depends(require_organization(Permission.APPROVE))
from app.modules.authentication.authorization with an {organization_id} UUID path
parameter, choosing the required permission for the operation. Filter every
resource query by the returned access.organization_id as well as resource ID.
Use Depends(require_platform(Permission.MANAGE_ORGANIZATIONS)) for global management.
Authentication alone does not authorize business operations. Attach guards explicitly
to every protected route. Existing health, readiness and status routes remain public.

## Manual Keycloak 26.8.4 configuration

1. Follow [the PKCE setup](KEYCLOAK.md) in each approved enterprise realm.
   Confirm the realm is in ACCESSTWIN_AUTH_REALMS and has an approved application
   organization row. The default realm is accesstwin-demo-tech. Missing rows
   require separate authorized onboarding. This feature never creates them.
2. Under Clients create an OpenID Connect client named accesstwin-api solely
   for the role namespace. Keep client authentication, Authorization, Standard
   flow, Implicit flow, Direct access grants, service accounts, device and CIBA
   flows disabled. Leave redirect URIs and web origins empty.
3. Under accesstwin-api > Roles create only organization-admin, security-analyst
   and auditor in enterprise realms. Use simple roles. Do not add them to default
   roles, composites or automatic group mappings.
4. In accesstwin-frontend > Client scopes > dedicated scope > Scope turn off
   Full Scope Allowed. Assign only approved accesstwin-api roles to the scope.
   This limits what can appear in a token. It does not assign roles to users.
   Retain the access-token audience mapper for accesstwin-api even for roleless users.
5. Verify the default roles client scope includes the client roles mapper.
   If absent, add a User Client Role mapper for accesstwin-api with multivalued
   String claim resource_access.accesstwin-api.roles, no prefix, access token
   enabled and ID token and UserInfo disabled. Avoid duplicate mappers.
6. Under Users > selected user > Role mapping > Assign role, filter by client
   and explicitly select only approved roles from accesstwin-api. Review inherited
   roles and scope mappings with Client scopes > Evaluate. Never copy tokens to logs.
7. Leave ACCESSTWIN_AUTH_PLATFORM_REALM unset to disable global access. Only after
   separate approval, provision an independently administered realm on the same
   trusted Keycloak server with the same frontend and API client configuration.
   Create and scope only platform-admin there. Restrict membership and administration.
   Set ACCESSTWIN_AUTH_PLATFORM_REALM to its exact realm name in backend process
   settings and restart. This explicitly trusts a new issuer. Do not include it in
   ACCESSTWIN_AUTH_REALMS or map it to any organization. Overlapping configuration
   prevents startup. An overlapping database row blocks authorization.

See the [Keycloak administration guide](https://www.keycloak.org/docs/latest/server_admin/)
for role scope mappings and protocol mappers.

## Verification

From repository root in PowerShell, run the offline suites.

~~~powershell
python -B -m unittest discover -s scripts -p test_provision_keycloak.py
Set-Location backend
.\.venv\Scripts\python.exe -B -m pytest --capture=sys -p no:cacheprovider -q
~~~

For manual checks use the [backend startup instructions](KEYCLOAK.md) with a
configured application database. Sign in through an approved PKCE client with
the configured frontend ID. Use fresh access tokens in memory via its bearer
authentication support. Disable request logging, tracing and redirects. Never
paste tokens into shell commands. Use these GET requests relative to
http://127.0.0.1:8000/api/v1/auth for each test identity.

| Path | Expected result |
|---|---|
| /permissions | 200 with organization_id and sorted permissions from the matrix. Global scope has null organization_id. No valid grants gives an empty list for a mapped user. |
| /verify/organizations | 204 only for the designated platform administrator |
| /verify/organizations/{organization_id}/identities | 204 for all three organization roles within their own organization only. No identity data is returned. |
| /verify/organizations/{organization_id}/approval | 204 only for an organization administrator using their own UUID from /permissions. Repeat with another UUID and expect 403. |

All probes deny insufficient permissions with 403. An unmapped enterprise
realm returns 403 even for /permissions. Missing, invalid or ID tokens return
401. Database or signing key service unavailability can return 503.
## Demo onboarding and browser verification

From the repository root, review scripts/onboard_demo_tech.sql and obtain human
approval from the database owner before running the following command. Use an
existing psql installation and the restricted application account. The existing
organizations migration must already be applied. Never use a superuser fallback.

~~~powershell
psql -X -W -h 127.0.0.1 -p 5433 -U accesstwin_app -d accesstwin -f scripts/onboard_demo_tech.sql
~~~

Enter the password only at the masked prompt. Confirm the target and type APPROVE
only after authorization. The script inserts a missing row, accepts an exact
existing mapping and aborts on conflicting metadata. Check for COMMIT and exit
code 0. No roles are assigned. An existing exact mapping needs no onboarding.

With the API running and port 5173 free, run one command per expected test user.
Use separate browser sessions or sign out between runs to avoid SSO reuse.

~~~powershell
python -B scripts/test_keycloak_login.py --role security-analyst
python -B scripts/test_keycloak_login.py --role auditor
python -B scripts/test_keycloak_login.py --role organization-admin
~~~

The default expectation is security-analyst. The helper checks /me, the exact
permissions, own identity access, own approval, foreign identity denial and global
denial. Append --other-organization followed by a known different organization UUID
for a real second tenant. Otherwise the helper uses a random different UUID.
Offline tests exercise two registered tenants. Exit 0 requires every check to pass.
