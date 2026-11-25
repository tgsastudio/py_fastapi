from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.rate_limit import (
    check_login_lockout,
    clear_login_failures,
    record_login_failure,
)
from app.core.security import (
    ADMIN_ACCESS_TOKEN_TYPE,
    create_access_token,
    verify_password_or_dummy,
)
from app.modules.admin.repository import AdminRepository
from app.modules.admin.schemas import AdminLoginRequest, AdminToken

ADMIN_SCOPES = ["catalog:write", "inventory:read", "inventory:write"]


async def authenticate_admin(
    db: AsyncSession,
    payload: AdminLoginRequest,
    redis: Redis | None = None,
    *,
    client_ip: str = "unknown",
) -> AdminToken:
    """驗證管理員帳密並簽發專用 admin_access JWT（含更嚴格的失敗鎖定門檻）。"""
    email = payload.email.strip().lower()
    await check_login_lockout(
        redis,
        scope="admin",
        client_ip=client_ip,
        identifier=email,
        max_failures=settings.admin_login_max_failures,
        lockout_seconds=settings.auth_login_lockout_seconds,
    )
    admin = await AdminRepository(db).get_by_email(email)
    hashed_password = admin.hashed_password if admin is not None else None
    password_is_valid = verify_password_or_dummy(payload.password, hashed_password)
    if admin is None or not password_is_valid:
        await record_login_failure(
            redis,
            scope="admin",
            client_ip=client_ip,
            identifier=email,
            lockout_seconds=settings.auth_login_lockout_seconds,
        )
        raise UnauthorizedError("Invalid administrator email or password")
    if not admin.is_active:
        raise ForbiddenError("Administrator account is inactive")

    await clear_login_failures(
        redis, scope="admin", client_ip=client_ip, identifier=email
    )
    return AdminToken(
        access_token=create_access_token(
            str(admin.id),
            scopes=ADMIN_SCOPES,
            token_type=ADMIN_ACCESS_TOKEN_TYPE,
        ),
        expires_in=settings.access_token_expire_minutes * 60,
    )
