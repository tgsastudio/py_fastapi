from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import PyJWTError
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import CurrentUser, decode_access_token
from app.db.redis import get_redis
from app.db.session import get_db

SessionDep = Annotated[AsyncSession, Depends(get_db)]
RedisDep = Annotated[Redis, Depends(get_redis)]

bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="BearerAuth",
    description=(
        "JWT access token. Obtain one from `POST /api/v1/auth/login`, then send "
        "`Authorization: Bearer <access_token>`."
    ),
    bearerFormat="JWT",
)


def _extract_scopes(payload: dict[str, Any]) -> list[str]:
    candidate = payload.get("scopes") or []
    if not isinstance(candidate, list):
        return []
    return [str(scope) for scope in candidate]


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> CurrentUser:
    if credentials is None:
        raise UnauthorizedError("Not authenticated")

    try:
        payload = decode_access_token(credentials.credentials)
    except PyJWTError as exc:
        raise UnauthorizedError("Invalid or expired token") from exc

    subject = payload.get("sub")
    if not subject:
        raise UnauthorizedError("Invalid token payload")

    return CurrentUser(subject=str(subject), scopes=_extract_scopes(payload))


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


def require_scopes(*required: str) -> Callable[..., Awaitable[CurrentUser]]:
    async def checker(user: CurrentUserDep) -> CurrentUser:
        if not set(required).issubset(user.scopes):
            raise ForbiddenError("Insufficient permissions")
        return user

    return checker
