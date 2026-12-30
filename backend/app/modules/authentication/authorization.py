"""Request-scoped authorization for the platform and individual organizations."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.modules.organizations.models import Organization

from .api import current_identity
from .policy import GRANTS, Permission, Role
from .verifier import Identity

router = APIRouter(prefix="/auth", tags=["authorization"])


class Access(BaseModel, frozen=True):
    organization_id: UUID | None
    permissions: tuple[Permission, ...]


def effective_access(
    request: Request,
    response: Response,
    identity: Identity = Depends(current_identity),
    session: Session = Depends(get_session, scope="function"),
) -> Access:
    response.headers["Cache-Control"] = "no-store"
    realm = identity.iss.rsplit("/", 1)[1]
    organization_id = session.execute(
        select(Organization.id).where(Organization.keycloak_realm == realm)
    ).scalar_one_or_none()
    platform = identity.iss == request.app.state.verifier.platform_issuer
    if (platform and organization_id is not None) or (not platform and organization_id is None):
        # Unmapped enterprise realm or a platform realm reused by an organization.
        raise HTTPException(403, "Forbidden")
    grants = {
        permission
        for role in identity.roles
        if (role == Role.PLATFORM_ADMIN) == platform
        for permission in GRANTS[role]
    }
    return Access(organization_id=organization_id, permissions=tuple(sorted(grants)))


def require_organization(permission: Permission):
    """Bind the route's organization_id to the verified tenant."""
    def authorize(
        organization_id: UUID = Path(), access: Access = Depends(effective_access)
    ) -> Access:
        if organization_id != access.organization_id or permission not in access.permissions:
            raise HTTPException(403, "Forbidden")
        return access

    return authorize


def require_platform(permission: Permission):
    def authorize(access: Access = Depends(effective_access)) -> Access:
        if access.organization_id is not None or permission not in access.permissions:
            raise HTTPException(403, "Forbidden")
        return access

    return authorize


@router.get("/permissions")
def permissions(access: Access = Depends(effective_access)) -> Access:
    return access


@router.get("/verify/organizations", status_code=204)
def verify_platform(
    access: Access = Depends(require_platform(Permission.MANAGE_ORGANIZATIONS)),
) -> None:
    pass


@router.get("/verify/organizations/{organization_id}/identities", status_code=204)
def verify_identity_access(
    access: Access = Depends(require_organization(Permission.VIEW_IDENTITIES)),
) -> None:
    pass


@router.get("/verify/organizations/{organization_id}/approval", status_code=204)
def verify_approval(
    access: Access = Depends(require_organization(Permission.APPROVE)),
) -> None:
    pass
