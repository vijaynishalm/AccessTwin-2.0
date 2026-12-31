"""Organization-scoped risk reads. Policy is selected server-side."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.modules.authentication.authorization import Access, require_organization
from app.modules.authentication.policy import Permission
from app.modules.graph_analysis.projection import GraphTooLarge, InvalidSnapshot, load
from .engine import assess
from .hybrid import Hybrid, hybrid
from .schemas import Assessment

router = APIRouter(prefix="/organizations/{organization_id}", tags=["risk analysis"])


def scoped_snapshot(snapshot_id: UUID | None = None,
          access: Access = Depends(require_organization(Permission.VIEW_RISKS)),
          session: Session = Depends(get_session, scope="function")):
    try:
        data = load(session, access.organization_id, snapshot_id)
        if data is None:
            raise HTTPException(404, "Snapshot unavailable")
        yield data
    except GraphTooLarge:
        raise HTTPException(413, "Snapshot exceeds graph size limits") from None
    except InvalidSnapshot:
        raise HTTPException(409, "Inconsistent snapshot") from None
    except ModuleNotFoundError as exc:
        if exc.name != "networkx":
            raise
        raise HTTPException(503, "Graph engine unavailable") from None


@router.get("/risks")
def risks(data=Depends(scoped_snapshot, scope="function")) -> Assessment:
    return assess(data)


@router.get("/risks/hybrid")
def hybrid_risks(request: Request, data=Depends(scoped_snapshot, scope="function")) -> Hybrid:
    return hybrid(data, getattr(request.app.state, "hybrid", None))
