import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.exceptions import TooManyRequestsError

logger = logging.getLogger(__name__)

# 原子化執行 INCR 並確保 key 必然有 TTL（若初次寫入或歷史 key 無 TTL 則補設）
_FIXED_WINDOW_SCRIPT = """
local current = redis.call('INCR', KEYS[1])
local ttl = redis.call('TTL', KEYS[1])
if current == 1 or ttl < 0 then
    redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
    ttl = tonumber(ARGV[1])
end
return {current, ttl}
"""

# 原子化累加失敗次數並刷新鎖定視窗 TTL
_RECORD_FAILURE_SCRIPT = """
local current = redis.call('INCR', KEYS[1])
redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
return current
"""


async def enforce_rate_limit(
    redis: Redis | None,
    *,
    key: str,
    max_requests: int,
    window_seconds: int,
) -> None:
    """以 Redis Lua 腳本原子化執行固定視窗限流；Redis 不可用時降級放行。"""
    if redis is None:
        return
    try:
        result = await redis.eval(_FIXED_WINDOW_SCRIPT, 1, key, window_seconds)
        count, ttl = int(result[0]), int(result[1])
        if count > max_requests:
            retry_after = ttl if ttl > 0 else window_seconds
            raise TooManyRequestsError(
                "Too many requests. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )
    except RedisError:
        logger.warning(
            "Redis unavailable while checking rate limit key=%s", key, exc_info=True
        )


def _failure_key(scope: str, client_ip: str, identifier: str) -> str:
    """以來源 IP 與帳號雙維度建立失敗計數鍵，避免單憑 email 遭外部惡意全域鎖帳。"""
    return f"auth:fail:{scope}:{client_ip}:{identifier}"


async def check_login_lockout(
    redis: Redis | None,
    *,
    scope: str,
    client_ip: str,
    identifier: str,
    max_failures: int,
    lockout_seconds: int,
) -> None:
    """檢查該來源對指定帳號是否處於失敗鎖定狀態（於密碼雜湊前執行以防 Argon2 DoS）。"""
    if redis is None:
        return
    key = _failure_key(scope, client_ip, identifier)
    try:
        raw = await redis.get(key)
        if raw is None:
            return
        if int(raw) >= max_failures:
            ttl = int(await redis.ttl(key))
            if ttl < 0:
                await redis.expire(key, lockout_seconds)
                ttl = lockout_seconds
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
    client_ip: str,
    identifier: str,
    lockout_seconds: int,
) -> None:
    """以 Lua 腳本原子化累加登入失敗次數並重設鎖定視窗 TTL。"""
    if redis is None:
        return
    key = _failure_key(scope, client_ip, identifier)
    try:
        await redis.eval(_RECORD_FAILURE_SCRIPT, 1, key, lockout_seconds)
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
    client_ip: str,
    identifier: str,
) -> None:
    """登入成功後清除該來源的失敗計數器。"""
    if redis is None:
        return
    key = _failure_key(scope, client_ip, identifier)
    try:
        await redis.delete(key)
    except RedisError:
        logger.warning(
            "Redis unavailable while clearing login failures key=%s",
            key,
            exc_info=True,
        )
