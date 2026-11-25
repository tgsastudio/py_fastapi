import logging
from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import TypeAdapter, ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.core.pagination import Page, PageParams
from app.db.redis import cache_get, cache_setex
from app.db.uow import UnitOfWork
from app.modules.catalog.models import (
    AttributeModel,
    AttributeValueModel,
    CategoryModel,
    ProductModel,
    SkuAttributeValueModel,
    SkuModel,
)
from app.modules.catalog.repository import (
    AttributeRepository,
    AttributeValueRepository,
    CategoryRepository,
    ProductRepository,
    SkuRepository,
)
from app.modules.catalog.schemas import (
    AttributeCreate,
    AttributeRead,
    AttributeValueCreate,
    AttributeValueRead,
    CategoryCreate,
    CategoryRead,
    CategoryTreeRead,
    CategoryUpdate,
    ProductCreate,
    ProductDetailRead,
    ProductRead,
    ProductUpdate,
    SkuCreate,
    SkuRead,
    SkuUpdate,
)

logger = logging.getLogger(__name__)

CACHE_TTL_SECONDS = 60
CATALOG_VERSION_KEY = "catalog:version"

_CATEGORY_TREE = TypeAdapter(list[CategoryTreeRead])
_ATTRIBUTE_LIST = TypeAdapter(list[AttributeRead])
_PRODUCT_PAGE = TypeAdapter(Page[ProductRead])
_PRODUCT_DETAIL = TypeAdapter(ProductDetailRead)


async def _cache_version(redis: Redis | None) -> int | None:
    """讀取 catalog 全域快取版本；Redis 不可用（或未提供）時回 None 以降級查 DB。"""
    if redis is None:
        return None
    try:
        return int(await redis.get(CATALOG_VERSION_KEY) or 0)
    except RedisError:
        logger.warning("Redis unavailable while reading cache version", exc_info=True)
        return None


async def _bump_cache_version(redis: Redis | None) -> None:
    """DB commit 成功後推進版本，使舊快取失效。"""
    if redis is None:
        return
    try:
        await redis.incr(CATALOG_VERSION_KEY)
    except RedisError:
        logger.warning("Redis unavailable while invalidating cache", exc_info=True)


async def bump_catalog_cache_version(redis: Redis | None) -> None:
    """讓其他領域在修改 catalog 快取資料後也能使快取失效。"""
    await _bump_cache_version(redis)


async def _cached[T](
    redis: Redis | None,
    name: str,
    adapter: TypeAdapter[Any],
    loader: Callable[[], Awaitable[T]],
) -> T:
    """通用版本號快取包裝器：命中時直接反序列化回傳，快取損毀或 Redis 異常時自動降級查 DB。"""
    version = await _cache_version(redis)
    key = f"catalog:{name}:{version}" if version is not None else None
    if redis is not None and key is not None:
        cached = await cache_get(redis, key)
        if cached is not None:
            try:
                return adapter.validate_json(cached)
            except ValidationError:
                logger.warning("Invalid catalog cache payload key=%s", key)
    value = await loader()
    # 不快取「不存在」結果
    if redis is not None and key is not None and value is not None:
        await cache_setex(
            redis, key, adapter.dump_json(value).decode(), ttl=CACHE_TTL_SECONDS
        )
    return value


# ── 分類 ──────────────────────────────────────────────
async def list_categories(
    db: AsyncSession, redis: Redis | None = None
) -> list[CategoryTreeRead]:
    return await _cached(
        redis, "categories", _CATEGORY_TREE, lambda: _load_category_tree(db)
    )


async def _load_category_tree(db: AsyncSession) -> list[CategoryTreeRead]:
    """將扁平的啟用分類清單在記憶體內 O(n) 組裝為多階層樹狀結構。"""
    categories = await CategoryRepository(db).list_active()
    nodes: dict[int, CategoryTreeRead] = {
        n.id: CategoryTreeRead(
            id=n.id,
            name=n.name,
            parent_id=n.parent_id,
            is_active=n.is_active,
            created_at=n.created_at,
            updated_at=n.updated_at,
        )
        for n in categories
    }
    roots: list[CategoryTreeRead] = []
    for node in nodes.values():
        # 若父分類已停用（不在啟用清單中），則視為孤立子樹並掛至根層級
        if node.parent_id and node.parent_id in nodes:
            nodes[node.parent_id].children.append(node)
        else:
            roots.append(node)
    return roots


async def create_category(
    db: AsyncSession, payload: CategoryCreate, redis: Redis | None = None
) -> CategoryRead:
    if payload.parent_id is not None:
        parent = await CategoryRepository(db).get(payload.parent_id)
        if parent is None:
            raise BadRequestError("Parent category does not exist")
    model = CategoryModel(**payload.model_dump())
    async with UnitOfWork(db):
        await CategoryRepository(db).add(model)
    await _bump_cache_version(redis)
    await db.refresh(model)
    return CategoryRead.model_validate(model)


async def update_category(
    db: AsyncSession,
    category_id: int,
    payload: CategoryUpdate,
    redis: Redis | None = None,
) -> CategoryRead | None:
    repository = CategoryRepository(db)
    model = await repository.get(category_id)
    if model is None:
        return None
    data = payload.model_dump(exclude_unset=True)
    new_parent_id = data.get("parent_id")
    if new_parent_id is not None:
        if new_parent_id == category_id:
            raise BadRequestError("Category cannot be its own parent")
        parent = await repository.get(new_parent_id)
        if parent is None:
            raise BadRequestError("Parent category does not exist")
        # 間接循環偵測：沿新父節點往上追祖，若遇到自己為其祖先則拒絕
        ancestor_id = parent.parent_id
        visited: set[int] = set()
        while ancestor_id is not None:
            if ancestor_id == category_id:
                raise BadRequestError("Category update would create a cycle")
            if ancestor_id in visited:
                break
            visited.add(ancestor_id)
            ancestor = await repository.get(ancestor_id)
            if ancestor is None:
                break
            ancestor_id = ancestor.parent_id
    async with UnitOfWork(db):
        for field, value in data.items():
            setattr(model, field, value)
        await repository.flush()
    await _bump_cache_version(redis)
    await db.refresh(model)
    return CategoryRead.model_validate(model)


async def delete_category(
    db: AsyncSession, category_id: int, redis: Redis | None = None
) -> bool:
    repository = CategoryRepository(db)
    model = await repository.get(category_id)
    if model is None:
        return False
    async with UnitOfWork(db):
        await repository.delete(model)
    await _bump_cache_version(redis)
    return True


# ── 規格屬性 ───────────────────────────────────────────
async def list_attributes(
    db: AsyncSession, redis: Redis | None = None
) -> list[AttributeRead]:
    return await _cached(
        redis, "attributes", _ATTRIBUTE_LIST, lambda: _load_attributes(db)
    )


async def _load_attributes(db: AsyncSession) -> list[AttributeRead]:
    attributes = await AttributeRepository(db).list_active()
    return [AttributeRead.model_validate(a) for a in attributes]


async def create_attribute(
    db: AsyncSession, payload: AttributeCreate, redis: Redis | None = None
) -> AttributeRead:
    model = AttributeModel(**payload.model_dump())
    async with UnitOfWork(db):
        await AttributeRepository(db).add(model)
    await _bump_cache_version(redis)
    await db.refresh(model)
    return AttributeRead.model_validate(model)


async def list_attribute_values(
    db: AsyncSession, attribute_id: int
) -> list[AttributeValueRead]:
    attribute = await AttributeRepository(db).get_active_with_values(attribute_id)
    if attribute is None:
        raise NotFoundError("Attribute not found")
    return [
        AttributeValueRead.model_validate(v) for v in attribute.values if v.is_active
    ]


async def create_attribute_value(
    db: AsyncSession,
    attribute_id: int,
    payload: AttributeValueCreate,
    redis: Redis | None = None,
) -> AttributeValueRead:
    attribute = await AttributeRepository(db).get(attribute_id)
    if attribute is None:
        raise NotFoundError("Attribute not found")
    model = AttributeValueModel(attribute_id=attribute_id, **payload.model_dump())
    async with UnitOfWork(db):
        await AttributeValueRepository(db).add(model)
    await _bump_cache_version(redis)
    await db.refresh(model)
    return AttributeValueRead.model_validate(model)


# ── 產品 ───────────────────────────────────────────────
def _sku_read(sku: SkuModel, *, active_only: bool = False) -> SkuRead:
    """序列化 SKU；前台公開查詢傳入 active_only=True 以排除已停用的規格值。"""
    attribute_values = [
        AttributeValueRead.model_validate(sav.attribute_value)
        for sav in sku.sku_attribute_values
        if not active_only or sav.attribute_value.is_active
    ]
    data = SkuRead.model_validate(sku)
    return data.model_copy(update={"attribute_values": attribute_values})


def _product_read(product: ProductModel) -> ProductRead:
    return ProductRead.model_validate(product)


def _product_detail_read(product: ProductModel) -> ProductDetailRead:
    return ProductDetailRead(
        **ProductRead.model_validate(product).model_dump(),
        skus=[_sku_read(s, active_only=True) for s in product.skus if s.is_active],
    )


async def list_products(
    db: AsyncSession, page: PageParams, redis: Redis | None = None
) -> Page[ProductRead]:
    return await _cached(
        redis,
        f"products:{page.limit}:{page.offset}",
        _PRODUCT_PAGE,
        lambda: _load_product_page(db, page),
    )


async def _load_product_page(db: AsyncSession, page: PageParams) -> Page[ProductRead]:
    repository = ProductRepository(db)
    rows = await repository.list_active(offset=page.offset, limit=page.limit)
    total = await repository.count_active()
    return Page[ProductRead](
        items=[_product_read(r) for r in rows],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


async def create_product(
    db: AsyncSession, payload: ProductCreate, redis: Redis | None = None
) -> ProductRead:
    repository = ProductRepository(db)
    if payload.category_id is not None:
        category = await CategoryRepository(db).get(payload.category_id)
        if category is None:
            raise BadRequestError("Category does not exist")
    model = ProductModel(**payload.model_dump())
    async with UnitOfWork(db):
        await repository.add(model)
    await _bump_cache_version(redis)
    await db.refresh(model)
    return ProductRead.model_validate(model)


async def get_product(
    db: AsyncSession, product_id: int, redis: Redis | None = None
) -> ProductDetailRead | None:
    return await _cached(
        redis,
        f"product:{product_id}",
        _PRODUCT_DETAIL,
        lambda: _load_product_detail(db, product_id),
    )


async def _load_product_detail(
    db: AsyncSession, product_id: int
) -> ProductDetailRead | None:
    product = await ProductRepository(db).get_active_detail(product_id)
    if product is None:
        return None
    return _product_detail_read(product)


async def update_product(
    db: AsyncSession,
    product_id: int,
    payload: ProductUpdate,
    redis: Redis | None = None,
) -> ProductRead | None:
    repository = ProductRepository(db)
    model = await repository.get(product_id)
    if model is None:
        return None
    data = payload.model_dump(exclude_unset=True)
    category_id = data.get("category_id")
    if category_id is not None:
        category = await CategoryRepository(db).get(category_id)
        if category is None:
            raise BadRequestError("Category does not exist")
    async with UnitOfWork(db):
        for field, value in data.items():
            setattr(model, field, value)
        await repository.flush()
    await _bump_cache_version(redis)
    await db.refresh(model)
    return ProductRead.model_validate(model)


async def delete_product(
    db: AsyncSession, product_id: int, redis: Redis | None = None
) -> bool:
    repository = ProductRepository(db)
    model = await repository.get(product_id)
    if model is None:
        return False
    async with UnitOfWork(db):
        await repository.delete(model)
    await _bump_cache_version(redis)
    return True


# ── SKU ────────────────────────────────────────────────
async def list_skus(db: AsyncSession, product_id: int) -> list[SkuRead]:
    repository = ProductRepository(db)
    product = await repository.get_active_detail(product_id)
    if product is None:
        raise NotFoundError("Product not found")
    return [_sku_read(s, active_only=True) for s in product.skus if s.is_active]


async def create_sku(
    db: AsyncSession,
    product_id: int,
    payload: SkuCreate,
    redis: Redis | None = None,
) -> SkuRead:
    product = await ProductRepository(db).get(product_id)
    if product is None:
        raise NotFoundError("Product not found")
    value_ids = payload.attribute_value_ids
    value_repo = AttributeValueRepository(db)
    attribute_values = list(await value_repo.list_by_ids(value_ids))
    if len(attribute_values) != len(set(value_ids)):
        raise BadRequestError("Some attribute values do not exist")
    # 同一 SKU 每個規格屬性最多只能選取一個規格值（例如不可同時指定兩個顏色）
    attribute_ids = [a.attribute_id for a in attribute_values]
    if len(set(attribute_ids)) != len(attribute_ids):
        raise BadRequestError("SKU can specify each attribute only once")
    model = SkuModel(
        product_id=product_id,
        **{k: v for k, v in payload.model_dump().items() if k != "attribute_value_ids"},
    )
    async with UnitOfWork(db):
        await SkuRepository(db).add(model)
        for av in attribute_values:
            db.add(SkuAttributeValueModel(sku_id=model.id, attribute_value_id=av.id))
        await db.flush()
    await _bump_cache_version(redis)
    sku = await SkuRepository(db).get_detail(model.id)
    if sku is None:
        raise BadRequestError("Failed to create sku")
    return _sku_read(sku)


async def get_sku(db: AsyncSession, sku_id: int) -> SkuRead | None:
    sku = await SkuRepository(db).get_active_detail(sku_id)
    if sku is None:
        return None
    return _sku_read(sku, active_only=True)


async def update_sku(
    db: AsyncSession, sku_id: int, payload: SkuUpdate, redis: Redis | None = None
) -> SkuRead | None:
    repository = SkuRepository(db)
    model = await repository.get_detail(sku_id)
    if model is None:
        return None
    data = payload.model_dump(exclude_unset=True)
    attribute_value_ids = data.pop("attribute_value_ids", None)
    async with UnitOfWork(db):
        for field, value in data.items():
            setattr(model, field, value)
        if attribute_value_ids is not None:
            value_repo = AttributeValueRepository(db)
            attribute_values = list(await value_repo.list_by_ids(attribute_value_ids))
            if len(attribute_values) != len(set(attribute_value_ids)):
                raise BadRequestError("Some attribute values do not exist")
            attribute_ids = [a.attribute_id for a in attribute_values]
            if len(set(attribute_ids)) != len(attribute_ids):
                raise BadRequestError("SKU can specify each attribute only once")
            # relationship 為 delete-orphan cascade，clear() 會同步 ORM 狀態並標記刪除
            model.sku_attribute_values.clear()
            await db.flush()
            for av in attribute_values:
                db.add(
                    SkuAttributeValueModel(sku_id=model.id, attribute_value_id=av.id)
                )
        await repository.flush()
    await _bump_cache_version(redis)
    sku = await repository.get_detail(sku_id)
    if sku is None:
        return None
    await db.refresh(sku, ["sku_attribute_values"])
    return _sku_read(sku)


async def delete_sku(db: AsyncSession, sku_id: int, redis: Redis | None = None) -> bool:
    repository = SkuRepository(db)
    model = await repository.get_detail(sku_id)
    if model is None:
        return False
    async with UnitOfWork(db):
        await repository.delete(model)
    await _bump_cache_version(redis)
    return True
