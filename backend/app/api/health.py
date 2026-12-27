"""Process liveness only. Dependency readiness belongs on a separate route."""
from typing import Literal

from fastapi import APIRouter

router = APIRouter()


@router.get("/health", tags=["operations"])
async def health() -> dict[str, Literal["ok"]]:
    return {"status": "ok"}
