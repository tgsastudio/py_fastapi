import logging
from datetime import UTC, datetime, timedelta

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
    create_access_token,
    generate_refresh_token,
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
from app.modules.users.service import normalize_email

logger = logging.getLogger(__name__)

ROLE_SCOPES: dict[str, list[str]] = {
    "user": ["items:read"],
}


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


async def authenticate_user(
    db: AsyncSession,
    payload: LoginRequest,
    redis: Redis | None = None,
    *,
    client_ip: str = "unknown",
) -> UserModel:
    """驗證會員帳密：先檢查失敗鎖定以防 Argon2 DoS，再進行防時序攻擊的密碼比對。"""
    email = normalize_email(payload.email)
    await check_login_lockout(
        redis,
        scope="member",
        client_ip=client_ip,
        identifier=email,
        max_failures=settings.auth_login_max_failures,
        lockout_seconds=settings.auth_login_lockout_seconds,
    )
    repository = UserRepository(db)
    user = await repository.get_by_email(email)
    hashed_password = user.hashed_password if user is not None else None
    password_is_valid = verify_password_or_dummy(payload.password, hashed_password)
    if user is None or not password_is_valid:
        await record_login_failure(
            redis,
            scope="member",
            client_ip=client_ip,
            identifier=email,
            lockout_seconds=settings.auth_login_lockout_seconds,
        )
        raise UnauthorizedError("Invalid email or password")
    if not user.is_active:
        raise ForbiddenError("Account is inactive")
    await clear_login_failures(
        redis, scope="member", client_ip=client_ip, identifier=email
    )
    return user


async def issue_tokens(db: AsyncSession, user: UserModel) -> TokenPair:
    """登入成功後簽發新的 access/refresh token 組合，並將 refresh token 雜湊寫入 DB。"""
    now = datetime.now(UTC)
    refresh_token, record = _new_refresh_record(user.id, now)
    async with UnitOfWork(db):
        await RefreshTokenRepository(db).add(record)
    return _build_token_pair(user, refresh_token)


async def refresh_tokens(
    db: AsyncSession, refresh_token: str, redis: Redis | None = None
) -> TokenPair:
    """執行 Refresh Token Rotation：撤銷舊權杖並換發新權杖；若偵測到已撤銷權杖重放則清空該會員全部 session。"""
    now = datetime.now(UTC)
    token_hash = hash_refresh_token(refresh_token)

    # ── Redis 快取：若已標記為撤銷，仍需檢查是否為重放攻擊
    if redis is not None:
        cached = await cache_get(redis, f"revoked:{token_hash}")
        if cached == "1":
            # 快取命中表示此 token 已撤銷。仍需查 DB 確認是否為重放，
            # 若是則撤銷該使用者所有有效 refresh token。
            repository = RefreshTokenRepository(db)
            record = await repository.get_by_hash(token_hash, for_update=True)
            if record is not None:
                async with UnitOfWork(db):
                    await repository.revoke_all_for_user(record.user_id, revoked_at=now)
                logger.warning(
                    "Revoked refresh token replayed (via cache); "
                    "all sessions revoked user_id=%s",
                    record.user_id,
                )
            raise UnauthorizedError("Refresh token has been revoked")

    repository = RefreshTokenRepository(db)
    record = await repository.get_by_hash(token_hash, for_update=True)
    if record is None:
        raise UnauthorizedError("Invalid refresh token")

    if record.revoked_at is not None:
        # 偵測到已撤銷的 refresh token 遭重放（疑似權杖外洩），撤銷該使用者全部有效 session 後拒絕請求
        async with UnitOfWork(db):
            await repository.revoke_all_for_user(record.user_id, revoked_at=now)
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
        remaining_seconds = int((_as_utc(record.expires_at) - now).total_seconds())
        old_ttl = max(remaining_seconds, 0) or 300
        await cache_setex(redis, f"revoked:{token_hash}", "1", ttl=old_ttl)

    return _build_token_pair(user, new_refresh_token)


async def revoke_refresh_token(
    db: AsyncSession, refresh_token: str, redis: Redis | None = None
) -> None:
    now = datetime.now(UTC)
    repository = RefreshTokenRepository(db)
    token_hash = hash_refresh_token(refresh_token)
    record = await repository.get_by_hash(token_hash, for_update=True)
    if record is None or record.revoked_at is not None:
        return
    async with UnitOfWork(db):
        record.revoked_at = now
        await repository.flush()
    # 同步寫入撤銷快取，TTL 為剩餘過期時間
    if redis is not None:
        # Check if token is already expired
        if _as_utc(record.expires_at) <= now:
            return
        ttl = max(0, int((_as_utc(record.expires_at) - now).total_seconds())) or 300
        await cache_setex(redis, f"revoked:{token_hash}", "1", ttl=ttl)
