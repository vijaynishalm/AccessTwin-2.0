"""Read-only identity graph endpoint."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.modules.authentication.authorization import Access, require_organization
from app.modules.authentication.policy import Permission
from .engine import render
from .projection import GraphTooLarge, InvalidSnapshot, load

router = APIRouter(prefix="/organizations/{organization_id}", tags=["identity graph"])


@router.get("/graph")
def graph(snapshot_id: UUID | None = None,
          access: Access = Depends(require_organization(Permission.VIEW_IDENTITIES)),
          session: Session = Depends(get_session, scope="function")) -> dict:
    try:
        data = load(session, access.organization_id, snapshot_id)
        if data is None:
            raise HTTPException(404, "Snapshot unavailable")
        return render(data)
    except GraphTooLarge:
        raise HTTPException(413, "Snapshot exceeds graph size limits") from None
    except InvalidSnapshot:
        raise HTTPException(409, "Inconsistent snapshot") from None
    except ModuleNotFoundError as exc:
        if exc.name != "networkx":
            raise
        raise HTTPException(503, "Graph engine unavailable") from None
