"""Independent liveness and database readiness probes."""
from typing import Literal

import anyio
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter()


@router.get("/health", tags=["operations"])
async def health() -> dict[str, Literal["ok"]]:
    return {"status": "ok"}


READY_TIMEOUT = 3.0


@router.get("/ready", tags=["operations"], responses={503: {"description": "Unavailable"}})
async def ready(request: Request) -> JSONResponse:
    database = request.app.state.database
    if database is not None:
        try:
            with anyio.fail_after(READY_TIMEOUT):
                await anyio.to_thread.run_sync(database.probe, abandon_on_cancel=True)
            return JSONResponse({"status": "ready"})
        except Exception:
            # Driver diagnostics can contain sensitive connection details.
            pass
    return JSONResponse({"status": "unavailable"}, status_code=503)
