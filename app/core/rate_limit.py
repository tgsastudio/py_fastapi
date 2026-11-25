import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.exceptions import TooManyRequestsError

logger = logging.getLogger(__name__)


async def enforce_rate_limit(
    redis: Redis | None,
    *,
    key: str,
    max_requests: int,
    window_seconds: int,
) -> None:
    """以 Redis 固定視窗計數器限制請求頻率；Redis 不可用時降級放行。"""
    if redis is None:
        return
    try:
        count = int(await redis.incr(key))
        if count == 1:
            await redis.expire(key, window_seconds)
        if count > max_requests:
            ttl = int(await redis.ttl(key))
            retry_after = ttl if ttl > 0 else window_seconds
            raise TooManyRequestsError(
                "Too many requests. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )
    except RedisError:
        logger.warning(
            "Redis unavailable while checking rate limit key=%s", key, exc_info=True
        )


def _failure_key(scope: str, identifier: str) -> str:
    return f"auth:fail:{scope}:{identifier}"


async def check_login_lockout(
    redis: Redis | None,
    *,
    scope: str,
    identifier: str,
    max_failures: int,
    lockout_seconds: int,
) -> None:
    """檢查帳號是否因連續登入失敗處於鎖定狀態（於密碼雜湊前執行以防 Argon2 DoS）。"""
    if redis is None:
        return
    key = _failure_key(scope, identifier)
    try:
        raw = await redis.get(key)
        if raw is None:
            return
        if int(raw) >= max_failures:
            ttl = int(await redis.ttl(key))
            retry_after = ttl if ttl > 0 else lockout_seconds
            raise TooManyRequestsError(
                "Too many failed login attempts. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )
    except RedisError:
        logger.warning(
            "Redis unavailable while checking login lockout key=%s", key, exc_info=True
        )


async def record_login_failure(
    redis: Redis | None,
    *,
    scope: str,
    identifier: str,
    lockout_seconds: int,
) -> None:
    """累加登入失敗次數並重設鎖定視窗 TTL。"""
    if redis is None:
        return
    key = _failure_key(scope, identifier)
    try:
        await redis.incr(key)
        await redis.expire(key, lockout_seconds)
    except RedisError:
        logger.warning(
            "Redis unavailable while recording login failure key=%s",
            key,
            exc_info=True,
        )


async def clear_login_failures(
    redis: Redis | None,
    *,
    scope: str,
    identifier: str,
) -> None:
    """登入成功後清除失敗計數器。"""
    if redis is None:
        return
    key = _failure_key(scope, identifier)
    try:
        await redis.delete(key)
    except RedisError:
        logger.warning(
            "Redis unavailable while clearing login failures key=%s",
            key,
            exc_info=True,
        )
