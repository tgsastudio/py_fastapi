from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import PyJWTError
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.rate_limit import enforce_rate_limit
from app.core.security import (
    CurrentUser,
    decode_access_token,
    decode_admin_access_token,
)
from app.db.redis import get_redis
from app.db.session import get_db
from app.modules.admin.repository import AdminRepository

SessionDep = Annotated[AsyncSession, Depends(get_db)]
RedisDep = Annotated[Redis | None, Depends(get_redis)]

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
    """解析並驗證一般會員的 Bearer JWT access token（無狀態驗證）。"""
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


async def get_current_admin(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: SessionDep,
) -> CurrentUser:
    """驗證管理員 JWT 並即時查詢 DB，確保停用或刪除後的管理員既有 Token 立即失效。"""
    if credentials is None:
        raise UnauthorizedError("Not authenticated")

    try:
        payload = decode_admin_access_token(credentials.credentials)
    except PyJWTError as exc:
        raise UnauthorizedError("Invalid or expired administrator token") from exc

    subject = payload.get("sub")
    if not subject:
        raise UnauthorizedError("Invalid administrator token payload")

    try:
        admin_id = int(subject)
    except (ValueError, TypeError) as exc:
        raise UnauthorizedError("Invalid administrator token payload") from exc

    # 即時回查資料庫確認管理員狀態，避免離職或停用後仍可憑未過期 Token 操作後台
    admin = await AdminRepository(db).get(admin_id)
    if admin is None:
        raise UnauthorizedError("Administrator no longer exists")
    if not admin.is_active:
        raise ForbiddenError("Administrator account is inactive")

    return CurrentUser(subject=str(subject), scopes=_extract_scopes(payload))


CurrentAdminDep = Annotated[CurrentUser, Depends(get_current_admin)]


def require_scopes(*required: str) -> Callable[..., Awaitable[CurrentUser]]:
    """依賴工廠：檢查一般會員是否具備指定的全部權限 scopes。"""

    async def checker(user: CurrentUserDep) -> CurrentUser:
        if not set(required).issubset(user.scopes):
            raise ForbiddenError("Insufficient permissions")
        return user

    return checker


def require_admin_scopes(*required: str) -> Callable[..., Awaitable[CurrentUser]]:
    """依賴工廠：檢查管理員是否具備指定的全部後台權限 scopes。"""

    async def checker(admin: CurrentAdminDep) -> CurrentUser:
        if not set(required).issubset(admin.scopes):
            raise ForbiddenError("Insufficient administrator permissions")
        return admin

    return checker


def get_client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


ClientIpDep = Annotated[str, Depends(get_client_ip)]


def rate_limit(
    scope: str, *, max_requests: int, window_seconds: int
) -> Callable[..., Awaitable[None]]:
    """依賴工廠：針對來源 IP 套用固定視窗速率限制，超過上限回傳 429。"""

    async def limiter(client_ip: ClientIpDep, redis: RedisDep) -> None:
        await enforce_rate_limit(
            redis,
            key=f"ratelimit:{scope}:{client_ip}",
            max_requests=max_requests,
            window_seconds=window_seconds,
        )

    return limiter
