"""Versioned API composition."""
from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1")


class ApiStatus(BaseModel):
    service: str
    api_version: str
    status: str


@router.get("/status", tags=["operations"])
async def status() -> ApiStatus:
    return ApiStatus(service="AccessTwin", api_version="v1", status="ok")
