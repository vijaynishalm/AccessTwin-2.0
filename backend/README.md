# AccessTwin backend

See [Keycloak authentication](KEYCLOAK.md) for client setup, trusted realms,
and verification of the protected GET /api/v1/auth/me endpoint.

## Local setup (Windows PowerShell)

Use the existing Python 3.12 environment. Tests require no running database. The frozen hybrid test can fit models if local selection artifacts exist. Run the full suite only when fitting is permitted.

```powershell
Set-Location C:\Users\Admin\Projects\AccessTwin-2.0\backend
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements-dev.txt
& $py -m pytest -q tests
```

After review, with PostgreSQL running, enter the existing accesstwin_app password.
The prompt hides input. The process and its children have plaintext access until
exit or cleanup. Use a dedicated PowerShell window. Stop Uvicorn with Ctrl+C.

```powershell
$secret = Read-Host 'accesstwin_app password' -AsSecureString
try {
    $env:ACCESSTWIN_DB_PASSWORD = [System.Net.NetworkCredential]::new('', $secret).Password
    & $py -m alembic upgrade head
    if ($LASTEXITCODE) { throw 'Migration failed' }
    & $py -m alembic current
    if ($LASTEXITCODE) { throw 'Revision check failed' }
    $env:ACCESSTWIN_HYBRID_ML = '0'
    & $py -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
} finally {
    $env:ACCESSTWIN_DB_PASSWORD = $null
    $secret.Dispose()
}
```

Expect revision 0002_identity_snapshots (head). In another PowerShell window run

```powershell
curl.exe -i http://127.0.0.1:8000/health
curl.exe -i http://127.0.0.1:8000/ready
curl.exe -i http://127.0.0.1:8000/api/v1/status
```

- GET /health returns HTTP 200 and `{"status":"ok"}` independently of PostgreSQL.
- GET /ready returns HTTP 200 and `{"status":"ready"}` on SELECT 1 or HTTP 503 and `{"status":"unavailable"}` on missing or invalid settings, failure or timeout. The three-second deadline bounds the HTTP probe. A worker may finish later. This checks connectivity only.
- GET /api/v1/status returns HTTP 200 and `{"service":"AccessTwin","api_version":"v1","status":"ok"}`. This describes the API only.
- Interactive API documentation is available at /docs.

## Configuration and boundaries

Set `$env:ACCESSTWIN_LOG_LEVEL = "WARNING"` before startup to suppress routine events. Supported values are INFO (default), WARNING and ERROR. Settings use process variables with dotenv loading disabled.

The application writes JSON response events to stderr. Only UTC time, severity, event name and HTTP status are included. Keep Uvicorn access logging disabled to avoid recording request URLs. Server diagnostics and third-party logs are independent. Never put credentials in URLs or exception text.

app/main.py assembles routers and middleware. app/core owns shared configuration and logging. app/api separates process health from versioned routes. app/modules reserves domain packages. Add future business logic within its owning package and expose explicit interfaces across domains. Operational logs do not implement the audit trail.

## Persistence

ACCESSTWIN_DB_HOST, ACCESSTWIN_DB_NAME and ACCESSTWIN_DB_USER are restricted to
127.0.0.1, accesstwin and accesstwin_app respectively. ACCESSTWIN_DB_PORT defaults
to 5433. Supply ACCESSTWIN_DB_PASSWORD unchanged, without URL encoding.
Restart after changing settings. Never supply Keycloak or administrator credentials.

The lifespan owns one lazy synchronous engine per application. Use
`Depends(get_session, scope="function")` from app.core.database on synchronous
routes so commit finishes before sending the response. Raise on failure for
rollback. Sessions close on both paths. Map expected domain errors explicitly.

Only Alembic changes schema. Register new models in migrations/env.py and review
generated revisions. The first downgrade removes organizations and its data.
Organization.updated_at is maintained on SQLAlchemy updates. Direct SQL writers
must set it themselves. Realm identifiers are local unique strings with no
cross-database queries or foreign keys.
