"""ASGI application entry point."""
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response

from app.api import health
from app.api.v1 import router as v1
from app.core.config import Settings
from app.core.logging import response_logger


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings if settings is not None else Settings()
    logger = response_logger(config.log_level)
    application = FastAPI(title="AccessTwin", version="0.1.0")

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
