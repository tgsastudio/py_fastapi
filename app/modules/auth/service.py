import logging
from datetime import UTC, datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ConflictError, ForbiddenError, UnauthorizedError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password_or_dummy,
)
from app.db.redis import cache_get, cache_setex
from app.db.uow import UnitOfWork
from app.modules.auth.models import RefreshTokenModel
from app.modules.auth.repository import RefreshTokenRepository
from app.modules.auth.schemas import LoginRequest, TokenPair
from app.modules.users.models import UserModel
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import UserCreate, UserRead

logger = logging.getLogger(__name__)

DEFAULT_ROLE = "user"
ROLE_SCOPES: dict[str, list[str]] = {
    "user": ["items:read"],
    "admin": ["items:read", "items:write", "catalog:write"],
}


def normalize_email(email: str) -> str:
    return email.strip().lower()


def scopes_for_role(role: str) -> list[str]:
    return list(ROLE_SCOPES.get(role, []))


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def _build_token_pair(user: UserModel, refresh_token: str) -> TokenPair:
    return TokenPair(
        access_token=create_access_token(
            str(user.id),
            scopes=scopes_for_role(user.role),
        ),
        refresh_token=refresh_token,
        expires_in=settings.access_token_expire_minutes * 60,
        refresh_expires_in=settings.refresh_token_expire_days * 24 * 60 * 60,
    )


def _new_refresh_record(user_id: int, now: datetime) -> tuple[str, RefreshTokenModel]:
    token = generate_refresh_token()
    record = RefreshTokenModel()
    record.user_id = user_id
    record.token_hash = hash_refresh_token(token)
    record.expires_at = now + timedelta(days=settings.refresh_token_expire_days)
    return token, record


async def register_user(db: AsyncSession, payload: UserCreate) -> UserRead:
    email = normalize_email(payload.email)
    repository = UserRepository(db)
    if await repository.get_by_email(email) is not None:
        raise ConflictError("Email is already registered")

    user = UserModel()
    user.email = email
    user.hashed_password = hash_password(payload.password)
    user.role = DEFAULT_ROLE
    user.is_active = True

    async with UnitOfWork(db):
        await repository.add(user)
    await db.refresh(user)
    return UserRead.model_validate(user)


async def authenticate_user(db: AsyncSession, payload: LoginRequest) -> UserModel:
    repository = UserRepository(db)
    user = await repository.get_by_email(normalize_email(payload.email))
    hashed_password = user.hashed_password if user is not None else None
    password_is_valid = verify_password_or_dummy(payload.password, hashed_password)
    if user is None or not password_is_valid:
        raise UnauthorizedError("Invalid email or password")
    if not user.is_active:
        raise ForbiddenError("Account is inactive")
    return user


async def issue_tokens(db: AsyncSession, user: UserModel) -> TokenPair:
    now = datetime.now(UTC)
    refresh_token, record = _new_refresh_record(user.id, now)
    async with UnitOfWork(db):
        await RefreshTokenRepository(db).add(record)
    return _build_token_pair(user, refresh_token)


async def refresh_tokens(
    db: AsyncSession, refresh_token: str, redis: Redis | None = None
) -> TokenPair:
    now = datetime.now(UTC)
    token_hash = hash_refresh_token(refresh_token)

    # ── Redis 快取：若已標記為撤銷，直接拒絕，避免 DB 查扣
    if redis is not None:
        cached = await cache_get(redis, f"revoked:{token_hash}")
        if cached == "1":
            raise UnauthorizedError("Refresh token has been revoked")

    repository = RefreshTokenRepository(db)
    record = await repository.get_by_hash(token_hash, for_update=True)
    if record is None:
        raise UnauthorizedError("Invalid refresh token")

    if record.revoked_at is not None:
        # A revoked token is being replayed. Treat it as a possible theft and
        # invalidate every active session for the user before rejecting it.
        await repository.revoke_all_for_user(record.user_id, revoked_at=now)
        await db.commit()
        logger.warning(
            "Revoked refresh token replayed; all sessions revoked user_id=%s",
            record.user_id,
        )
        raise UnauthorizedError("Refresh token has been revoked")

    if _as_utc(record.expires_at) <= now:
        raise UnauthorizedError("Refresh token has expired")

    user = await UserRepository(db).get(record.user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("User is not allowed to refresh tokens")

    new_refresh_token, new_record = _new_refresh_record(user.id, now)
    async with UnitOfWork(db):
        record.revoked_at = now
        await repository.flush()
        await repository.add(new_record)
    # ── 將舊 refresh token hash 寫入快取，TTL 為剩餘過期時間
    if redis is not None:
        old_ttl = int((record.expires_at - now).total_seconds()) or 300
        await cache_setex(redis, f"revoked:{token_hash}", "1", ttl=old_ttl)

    return _build_token_pair(user, new_refresh_token)


async def revoke_refresh_token(
    db: AsyncSession, refresh_token: str, redis: Redis | None = None
) -> None:
    repository = RefreshTokenRepository(db)
    token_hash = hash_refresh_token(refresh_token)
    record = await repository.get_by_hash(token_hash)
    if record is None or record.revoked_at is not None:
        return
    async with UnitOfWork(db):
        record.revoked_at = datetime.now(UTC)
        await repository.flush()
    # 同步寫入撤銷快取，TTL 為剩餘過期時間
    if redis is not None:
        # Check if token is already expired
        if record.expires_at <= datetime.now(UTC):
            return
        ttl = (
            max(0, int((record.expires_at - datetime.now(UTC)).total_seconds())) or 300
        )
        await cache_setex(redis, f"revoked:{token_hash}", "1", ttl=ttl)


async def get_profile(db: AsyncSession, subject: str) -> UserRead:
    try:
        user_id = int(subject)
    except ValueError as exc:
        raise UnauthorizedError("Invalid token subject") from exc

    user = await UserRepository(db).get(user_id)
    if user is None:
        raise UnauthorizedError("User no longer exists")
    if not user.is_active:
        raise ForbiddenError("Account is inactive")
    return UserRead.model_validate(user)
