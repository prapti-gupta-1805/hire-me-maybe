from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import AuthError, AuthVerifier, Identity
from app.services import users
from core.db.models import User
from core.db.session import get_sessionmaker


async def get_db() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


def get_redis(request: Request) -> Redis:
    return request.app.state.redis


DbSession = Annotated[AsyncSession, Depends(get_db)]
RedisClient = Annotated[Redis, Depends(get_redis)]


# --- auth ----------------------------------------------------------------------------
def get_auth_verifier(request: Request) -> AuthVerifier:
    verifier: AuthVerifier | None = request.app.state.auth_verifier
    if verifier is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "sign-in is not configured")
    return verifier


# auto_error=False: we raise our own 401 with a consistent body instead of FastAPI's 403.
_bearer = HTTPBearer(auto_error=False, description="Supabase access token")


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"}
    )


async def get_identity(
    verifier: Annotated[AuthVerifier, Depends(get_auth_verifier)],
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Identity:
    if creds is None:
        raise _unauthorized("missing bearer token")
    try:
        return await verifier.verify(creds.credentials)
    except AuthError as e:
        raise _unauthorized(str(e)) from e


async def get_user_any_state(
    db: DbSession, identity: Annotated[Identity, Depends(get_identity)]
) -> User:
    """The signed-in user, created on first sight. Includes accounts pending deletion,
    so the restore endpoint can still reach them."""
    if not identity.email:
        raise _unauthorized("token has no email")
    return await users.upsert_from_identity(db, identity)


async def get_current_user(user: Annotated[User, Depends(get_user_any_state)]) -> User:
    if user.deleted_at is not None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "this account is scheduled for deletion; POST /me/restore to cancel",
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
AnyStateUser = Annotated[User, Depends(get_user_any_state)]
