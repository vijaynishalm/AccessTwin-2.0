"""Versioned API composition."""
from fastapi import APIRouter
from pydantic import BaseModel

from app.modules.authentication.api import router as auth_router
from app.modules.authentication.authorization import router as authorization_router
from app.modules.identities.api import router as inventory_router
from app.modules.graph_analysis.api import router as graph_router
from app.modules.risk_analysis.api import router as risk_router
from app.modules.simulation.api import router as simulation_router

router = APIRouter(prefix="/api/v1")
router.include_router(auth_router)
router.include_router(authorization_router)
router.include_router(inventory_router)
router.include_router(graph_router)
router.include_router(risk_router)
router.include_router(simulation_router)


class ApiStatus(BaseModel):
    service: str
    api_version: str
    status: str


@router.get("/status", tags=["operations"])
async def status() -> ApiStatus:
    return ApiStatus(service="AccessTwin", api_version="v1", status="ok")
