"""Shared bearer authentication and minimal identity endpoint."""
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .verifier import Identity, KeysUnavailable

router = APIRouter(prefix="/auth", tags=["authentication"])
bearer = HTTPBearer(auto_error=False)


async def current_identity(
    request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)
) -> Identity:
    if credentials and len(request.headers.getlist("authorization")) == 1:
        try:
            return await request.app.state.verifier.verify(credentials.credentials)
        except KeysUnavailable:
            raise HTTPException(503, "Authentication unavailable") from None
        except (jwt.PyJWTError, ValueError, TypeError, OverflowError, RecursionError):
            pass
    raise HTTPException(401, "Unauthorized", headers={"WWW-Authenticate": "Bearer"})


@router.get("/me")
async def me(response: Response, identity: Identity = Depends(current_identity)) -> Identity:
    response.headers["Cache-Control"] = "no-store"
    return identity
