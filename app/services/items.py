import json
import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.item import ItemModel
from app.schemas.item import ItemCreate, ItemRead

logger = logging.getLogger(__name__)

LIST_CACHE_KEY = "items:list"
ITEM_CACHE_KEY = "items:{item_id}"
LIST_VERSION_KEY = "items:list:version"
ITEM_VERSION_KEY = "items:{item_id}:version"
CACHE_TTL_SECONDS = 60


async def _cache_version(redis: Redis, key: str) -> int | None:
    try:
        version = await redis.get(key)
    except (RedisError, ValueError):
        logger.warning("Redis unavailable while reading cache version", exc_info=True)
        return None
    return int(version or 0)


async def _bump_cache_version(redis: Redis, key: str) -> None:
    try:
        await redis.incr(key)
    except RedisError:
        logger.warning("Redis unavailable while invalidating cache", exc_info=True)


async def create_item(db: AsyncSession, redis: Redis, item: ItemCreate) -> ItemRead:
    db_item = ItemModel(**item.model_dump())
    db.add(db_item)
    await db.commit()
    await db.refresh(db_item)
    await _bump_cache_version(redis, LIST_VERSION_KEY)
    return ItemRead.model_validate(db_item)


async def list_items(db: AsyncSession, redis: Redis) -> list[ItemRead]:
    version = await _cache_version(redis, LIST_VERSION_KEY)
    cache_key = f"{LIST_CACHE_KEY}:{version}" if version is not None else None
    if cache_key is not None:
        try:
            cached = await redis.get(cache_key)
        except RedisError:
            logger.warning(
                "Redis unavailable while reading item list cache", exc_info=True
            )
            cached = None
        if cached is not None:
            return [ItemRead.model_validate(item) for item in json.loads(cached)]

    result = await db.execute(select(ItemModel).order_by(ItemModel.id))
    items = [ItemRead.model_validate(item) for item in result.scalars().all()]
    if cache_key is not None:
        try:
            await redis.set(
                cache_key,
                json.dumps([item.model_dump(mode="json") for item in items]),
                ex=CACHE_TTL_SECONDS,
            )
        except RedisError:
            logger.warning(
                "Redis unavailable while writing item list cache", exc_info=True
            )
    return items


async def get_item(db: AsyncSession, redis: Redis, item_id: int) -> ItemRead | None:
    version = await _cache_version(redis, ITEM_VERSION_KEY.format(item_id=item_id))
    item_cache_key = ITEM_CACHE_KEY.format(item_id=item_id)
    cache_key = f"{item_cache_key}:{version}" if version is not None else None
    if cache_key is not None:
        try:
            cached = await redis.get(cache_key)
        except RedisError:
            logger.warning("Redis unavailable while reading item cache", exc_info=True)
            cached = None
        if cached is not None:
            return ItemRead.model_validate_json(cached)

    db_item = await db.get(ItemModel, item_id)
    if db_item is None:
        return None

    item = ItemRead.model_validate(db_item)
    if cache_key is not None:
        try:
            await redis.set(cache_key, item.model_dump_json(), ex=CACHE_TTL_SECONDS)
        except RedisError:
            logger.warning("Redis unavailable while writing item cache", exc_info=True)
    return item


async def update_item(
    db: AsyncSession,
    redis: Redis,
    item_id: int,
    item: ItemCreate,
) -> ItemRead | None:
    db_item = await db.get(ItemModel, item_id)
    if db_item is None:
        return None

    for field, value in item.model_dump().items():
        setattr(db_item, field, value)
    await db.commit()
    await db.refresh(db_item)
    await _bump_cache_version(redis, LIST_VERSION_KEY)
    await _bump_cache_version(redis, ITEM_VERSION_KEY.format(item_id=item_id))
    return ItemRead.model_validate(db_item)


async def delete_item(db: AsyncSession, redis: Redis, item_id: int) -> bool:
    db_item = await db.get(ItemModel, item_id)
    if db_item is None:
        return False

    await db.delete(db_item)
    await db.commit()
    await _bump_cache_version(redis, LIST_VERSION_KEY)
    await _bump_cache_version(redis, ITEM_VERSION_KEY.format(item_id=item_id))
    return True
