"""Read immutable inventory pages under the authenticated tenant."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.modules.authentication.authorization import Access, require_organization
from app.modules.authentication.policy import Permission
from . import models as m
from .sync import history

router = APIRouter(prefix="/organizations/{organization_id}", tags=["inventory"])
authorize = require_organization(Permission.VIEW_IDENTITIES)


@router.get("/sync/status")
def status(access: Access = Depends(authorize),
           session: Session = Depends(get_session, scope="function"),
           offset: int = Query(0, ge=0, le=10000000),
           limit: int = Query(50, ge=1, le=200)):
    rows = session.scalars(history(access.organization_id).offset(offset).limit(limit + 1)).all()
    return {"items": rows[:limit], "has_more": len(rows) > limit}


class IdentityItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    organization_id: UUID
    snapshot_id: UUID
    id: str
    enabled: bool
    service_client_id: str | None
    display_label: str | None = None


class IdentityPage(BaseModel):
    snapshot_id: UUID | None
    items: list[IdentityItem]
    has_more: bool


def register(resource, model, response_model=None):
    def page(access: Access = Depends(authorize),
             session: Session = Depends(get_session, scope="function"),
             offset: int = Query(0, ge=0, le=10000000),
             limit: int = Query(50, ge=1, le=200),
             snapshot_id: UUID | None = None):
        org = access.organization_id
        query = history(org)
        if snapshot_id is not None:
            query = query.where(m.Snapshot.snapshot_id == snapshot_id)
        snapshot = session.scalar(query.limit(1))
        if snapshot is None:
            if snapshot_id:
                raise HTTPException(404, "Snapshot unavailable")
            return {"snapshot_id": None, "items": [], "has_more": False}
        rows = session.scalars(select(model).where(
            model.organization_id == org, model.snapshot_id == snapshot.snapshot_id
        ).order_by(model.id).offset(offset).limit(limit + 1)).all()
        return {"snapshot_id": snapshot.snapshot_id, "items": rows[:limit],
                "has_more": len(rows) > limit}

    router.add_api_route("/" + resource, page, methods=["GET"], name="list_" + resource,
                         response_model=response_model)


register("identities", m.Identity, IdentityPage)
register("clients", m.Client)
register("groups", m.Group)
register("roles", m.Role)
