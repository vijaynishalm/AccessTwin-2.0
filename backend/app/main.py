"""ASGI application entry point."""
from collections.abc import Awaitable, Callable

from contextlib import asynccontextmanager
import os

from pydantic import ValidationError
from fastapi import FastAPI, Request, Response

from app.api import health
from app.api.v1 import router as v1
from app.core.config import DatabaseSettings, Settings
from app.core.database import Database, build_engine
from app.core.logging import response_logger
from app.modules.authentication.verifier import AuthSettings, Verifier
from app.modules.risk_analysis.hybrid import initialize


@asynccontextmanager
async def lifespan(application: FastAPI):
    application.state.verifier = Verifier(AuthSettings())
    application.state.hybrid = initialize() if os.getenv("ACCESSTWIN_HYBRID_ML") == "1" else None
    application.state.database = None
    try:
        settings = DatabaseSettings()
    except ValidationError:
        pass  # Liveness remains available without valid database configuration.
    else:
        application.state.database = Database(build_engine(settings))
    try:
        yield
    finally:
        if application.state.database is not None:
            application.state.database.engine.dispose()
            application.state.database = None


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings if settings is not None else Settings()
    logger = response_logger(config.log_level)
    application = FastAPI(title="AccessTwin", version="0.1.0", lifespan=lifespan)

    @application.middleware("http")
    async def log_response(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        try:
            response = await call_next(request)
        except Exception:
            logger.error("response", extra={"status_code": 500})
            raise
        logger.info("response", extra={"status_code": response.status_code})
        return response

    application.include_router(health.router)
    application.include_router(v1.router)
    return application


app = create_app()
