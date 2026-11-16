from fastapi import Request
from redis.asyncio import Redis


def get_redis(request: Request) -> Redis:
    return request.app.state.redis


async def _cache_get(redis: Redis, key: str) -> str | None:
    """從 Redis 取值，若不存在返回 None"""
    return await redis.get(key)


async def _cache_setex(redis: Redis, key: str, value: str, ttl: int) -> None:
    """設值並指定過期秒數"""
    await redis.setex(key, ttl, value)
