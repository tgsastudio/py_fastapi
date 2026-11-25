import json
import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Page, PageParams
from app.db.uow import UnitOfWork
from app.modules.items.models import ItemModel
from app.modules.items.repository import ItemRepository
from app.modules.items.schemas import ItemCreate, ItemRead

logger = logging.getLogger(__name__)

LIST_CACHE_KEY = "items:list"
ITEM_CACHE_KEY = "items:{item_id}"
LIST_VERSION_KEY = "items:list:version"
ITEM_VERSION_KEY = "items:{item_id}:version"
CACHE_TTL_SECONDS = 60


async def cache_version(redis: Redis | None, key: str) -> int | None:
    """讀取快取版本號；Redis 不可用時回傳 None 以降級直接查詢資料庫。"""
    if redis is None:
        return None
    try:
        version = await redis.get(key)
    except RedisError:
        logger.warning("Redis unavailable while reading cache version", exc_info=True)
        return None
    return int(version or 0)


async def bump_cache_version(redis: Redis | None, key: str) -> None:
    """以 INCR 推進版本號使舊分頁快取自然失效，避免使用 KEYS 掃描阻塞 Redis。"""
    if redis is None:
        return
    try:
        await redis.incr(key)
    except RedisError:
        logger.warning("Redis unavailable while invalidating cache", exc_info=True)


async def create_item(
    db: AsyncSession, redis: Redis | None, item: ItemCreate
) -> ItemRead:
    repository = ItemRepository(db)
    db_item = ItemModel(**item.model_dump())
    async with UnitOfWork(db):
        await repository.add(db_item)
    await db.refresh(db_item)
    await bump_cache_version(redis, LIST_VERSION_KEY)
    return ItemRead.model_validate(db_item)


async def list_items(
    db: AsyncSession, redis: Redis | None, page: PageParams
) -> Page[ItemRead]:
    version = await cache_version(redis, LIST_VERSION_KEY)
    cache_key = (
        f"{LIST_CACHE_KEY}:{version}:{page.limit}:{page.offset}"
        if version is not None
        else None
    )
    if redis is not None and cache_key is not None:
        try:
            cached = await redis.get(cache_key)
        except RedisError:
            logger.warning(
                "Redis unavailable while reading item list cache", exc_info=True
            )
            cached = None
        if cached is not None:
            return Page[ItemRead].model_validate(json.loads(cached))

    repository = ItemRepository(db)
    rows = await repository.list(offset=page.offset, limit=page.limit)
    total = await repository.count()
    result = Page[ItemRead](
        items=[ItemRead.model_validate(row) for row in rows],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )
    if redis is not None and cache_key is not None:
        try:
            await redis.set(
                cache_key,
                result.model_dump_json(),
                ex=CACHE_TTL_SECONDS,
            )
        except RedisError:
            logger.warning(
                "Redis unavailable while writing item list cache", exc_info=True
            )
    return result


async def get_item(
    db: AsyncSession, redis: Redis | None, item_id: int
) -> ItemRead | None:
    version = await cache_version(redis, ITEM_VERSION_KEY.format(item_id=item_id))
    item_cache_key = ITEM_CACHE_KEY.format(item_id=item_id)
    cache_key = f"{item_cache_key}:{version}" if version is not None else None
    if redis is not None and cache_key is not None:
        try:
            cached = await redis.get(cache_key)
        except RedisError:
            logger.warning("Redis unavailable while reading item cache", exc_info=True)
            cached = None
        if cached is not None:
            return ItemRead.model_validate_json(cached)

    repository = ItemRepository(db)
    db_item = await repository.get(item_id)
    if db_item is None:
        return None

    item = ItemRead.model_validate(db_item)
    if redis is not None and cache_key is not None:
        try:
            await redis.set(cache_key, item.model_dump_json(), ex=CACHE_TTL_SECONDS)
        except RedisError:
            logger.warning("Redis unavailable while writing item cache", exc_info=True)
    return item


async def update_item(
    db: AsyncSession,
    redis: Redis | None,
    item_id: int,
    item: ItemCreate,
) -> ItemRead | None:
    repository = ItemRepository(db)
    db_item = await repository.get(item_id)
    if db_item is None:
        return None

    async with UnitOfWork(db):
        for field, value in item.model_dump().items():
            setattr(db_item, field, value)
        await repository.flush()
    await db.refresh(db_item)
    await bump_cache_version(redis, LIST_VERSION_KEY)
    await bump_cache_version(redis, ITEM_VERSION_KEY.format(item_id=item_id))
    return ItemRead.model_validate(db_item)


async def delete_item(db: AsyncSession, redis: Redis | None, item_id: int) -> bool:
    repository = ItemRepository(db)
    db_item = await repository.get(item_id)
    if db_item is None:
        return False

    async with UnitOfWork(db):
        await repository.delete(db_item)
    await bump_cache_version(redis, LIST_VERSION_KEY)
    await bump_cache_version(redis, ITEM_VERSION_KEY.format(item_id=item_id))
    return True
