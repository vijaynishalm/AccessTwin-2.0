# AccessTwin backend

One Python 3.12 process hosts the FastAPI application. Run these PowerShell commands from the repository root. The virtual environment stays inside backend. Activation is optional.

```powershell
Set-Location .\backend
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q tests
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

For runtime dependencies alone, install requirements.txt. Version ranges allow patch updates. No database, credentials, configuration files or containers are needed.

From another PowerShell window, check the running server.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/api/v1/status
```

- GET /health returns HTTP 200 and `{"status":"ok"}` when the process responds. Keep dependency probes on a future readiness route.
- GET /api/v1/status returns HTTP 200 and `{"service":"AccessTwin","api_version":"v1","status":"ok"}`. This describes the API only.
- Interactive API documentation is available at /docs.

## Configuration and boundaries

Set `$env:ACCESSTWIN_LOG_LEVEL = "WARNING"` before startup to suppress routine events. Supported values are INFO (default), WARNING and ERROR. Settings use process variables with dotenv loading disabled.

The application writes JSON response events to stderr. Only UTC time, severity, event name and HTTP status are included. Keep Uvicorn access logging disabled to avoid recording request URLs. Server diagnostics and third-party logs are independent. Never put credentials in URLs or exception text.

app/main.py assembles routers and middleware. app/core owns shared configuration and logging. app/api separates process health from versioned routes. app/modules reserves domain packages. Add future business logic within its owning package and expose explicit interfaces across domains. Operational logs do not implement the audit trail.

SQLAlchemy and Alembic are declared for later persistence work. There is no engine, driver, migration environment, readiness probe or identity provider integration yet.
