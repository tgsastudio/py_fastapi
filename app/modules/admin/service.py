from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import (
    ADMIN_ACCESS_TOKEN_TYPE,
    create_access_token,
    verify_password_or_dummy,
)
from app.modules.admin.repository import AdminRepository
from app.modules.admin.schemas import AdminLoginRequest, AdminToken

ADMIN_SCOPES = ["catalog:write", "inventory:read", "inventory:write"]


async def authenticate_admin(
    db: AsyncSession, payload: AdminLoginRequest
) -> AdminToken:
    email = payload.email.strip().lower()
    admin = await AdminRepository(db).get_by_email(email)
    hashed_password = admin.hashed_password if admin is not None else None
    password_is_valid = verify_password_or_dummy(payload.password, hashed_password)
    if admin is None or not password_is_valid:
        raise UnauthorizedError("Invalid administrator email or password")
    if not admin.is_active:
        raise ForbiddenError("Administrator account is inactive")

    return AdminToken(
        access_token=create_access_token(
            str(admin.id),
            scopes=ADMIN_SCOPES,
            token_type=ADMIN_ACCESS_TOKEN_TYPE,
        ),
        expires_in=settings.access_token_expire_minutes * 60,
    )
