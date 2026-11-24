import logging

from fastapi import Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


def get_redis(request: Request) -> Redis | None:
    return getattr(request.app.state, "redis", None)


async def cache_get(redis: Redis, key: str) -> str | None:
    """從 Redis 取值，若不存在返回 None"""
    try:
        return await redis.get(key)
    except RedisError:
        logger.warning("Redis unavailable while reading cache", exc_info=True)
        return None


async def cache_setex(redis: Redis, key: str, value: str, ttl: int) -> None:
    """設值並指定過期秒數"""
    if ttl <= 0:
        return
    try:
        await redis.setex(key, ttl, value)
    except RedisError:
        logger.warning("Redis unavailable while writing cache", exc_info=True)
