# Keycloak authentication

## Manual realm setup

In Keycloak 26.8.4 select **accesstwin-demo-tech** with a realm-scoped operator.
The backend requires only public metadata. It has no administrator credentials.

1. Create an OpenID Connect client **accesstwin-frontend**. Turn Client authentication
   and Authorization off. Enable Standard flow only. Disable Implicit flow, Direct
   access grants, service accounts and device or backchannel grants.
2. Set Valid redirect URIs to the exact SPA callback, for example
   `http://localhost:5173/auth/callback`, and Web origins to
   `http://localhost:5173`. Avoid wildcards. In Advanced settings enforce
   Proof Key for Code Exchange Code Challenge Method **S256**. Save.
3. Open the client's Client scopes, select its dedicated scope, and configure
   a new **Audience** mapper. Set Included Custom Audience to **accesstwin-api**.
   Enable Add to access token and disable Add to ID token. Use RS256 for access
   token signatures. Issue fresh tokens after mapper changes.
4. Register the exact post-logout redirect `http://localhost:5173`. The React
   dashboard uses scope `openid`, response type `code`, single-use state and a
   fresh S256 challenge. It exchanges the code with the matching verifier and
   sends only the access token as a bearer token to the API. The dashboard
   ignores ID tokens and uses the verified API identity. Logout uses the client
   ID and origin, so Keycloak may request confirmation. The SPA handles the
   browser callback. Keep credentials out of URLs and logs.

See the [Keycloak administration guide](https://www.keycloak.org/docs/latest/server_admin/)
and [JWT best practices](https://www.rfc-editor.org/rfc/rfc8725).

## Backend

Install requirements as described in README. HTTPX handles discovery and
PyJWT[crypto] verifies signatures. Process settings use prefix `ACCESSTWIN_AUTH_`.
Restart after changes. Defaults follow.

| Suffix | Default | Meaning |
| --- | --- | --- |
| BASE_URL | http://localhost:8080 | Root origin. Use HTTPS outside loopback |
| REALMS | `["accesstwin-demo-tech"]` | JSON array, up to 32 trusted realms on this origin |
| AUDIENCE | accesstwin-api | Required API audience |
| TTL_SECONDS | 300 | Per-worker key lifetime, 30 to 3600 seconds |
| TIMEOUT_SECONDS | 3 | Total discovery and JWKS deadline, positive and at most 10 seconds |

Default issuer is `http://localhost:8080/realms/accesstwin-demo-tech`.
Unverified issuer selects only a configured realm. Discovery must agree with
the issuer and its standard Keycloak certificate path. Redirects are disabled.
Each worker caches up to 64 keys per realm. A missing kid value fails immediately.
An unfamiliar kid triggers a refresh at most once per ten seconds per realm.
Use a new kid for rotation and publish keys before signing. Removed keys may
remain usable until TTL. Expired keys are never used on refresh failure.

Use `Depends(current_identity)` from `app.modules.authentication.api`.
The verifier checks RS256, issuer, audience, exp, iat, optional nbf, nonblank
subject and Keycloak payload typ Bearer. Use (iss, sub) together. Any trusted
realm client issued a qualifying access token can authenticate. Limit audience
mapper assignments accordingly. There is no session introspection or immediate
revocation. See [authorization](AUTHORIZATION.md) for role mappings and verification.

## PowerShell 7 smoke test

From backend start the API in one terminal.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

In another terminal use the following loopback-only checks. The first protected
request should return 401. Enter a short-lived access token from the interactive
flow at the hidden prompt. Repeat with an ID token to confirm 401.

```powershell
$api = 'http://127.0.0.1:8000'
foreach ($path in '/health','/ready','/api/v1/status','/api/v1/auth/me') {
    $result = Invoke-WebRequest "$api$path" -SkipHttpErrorCheck
    "$path $($result.StatusCode)"
}
$access = Read-Host 'Access token' -AsSecureString
try {
    Invoke-RestMethod "$api/api/v1/auth/me" -Authentication Bearer -Token $access -AllowUnencryptedAuthentication -MaximumRedirection 0
} finally {
    $access.Dispose()
    Remove-Variable access
}
```

Successful authentication returns only iss and sub. Invalid credentials return
401 with a Bearer challenge. Unavailable verification keys return 503.
Health and status remain public. Readiness depends on database connectivity
and can return 503 independently. Use HTTPS in deployment and remove
`-AllowUnencryptedAuthentication`.
