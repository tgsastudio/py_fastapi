from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError
from app.core.pagination import Page, PageParams
from app.db.uow import UnitOfWork
from app.modules.catalog.service import bump_catalog_cache_version
from app.modules.inventory.models import InventoryAdjustmentModel
from app.modules.inventory.repository import InventoryRepository
from app.modules.inventory.schemas import (
    InventoryAdjustmentCreate,
    InventoryAdjustmentRead,
    InventoryLevelRead,
)

MAX_STOCK = 2_147_483_647


async def get_inventory(db: AsyncSession, sku_id: int) -> InventoryLevelRead | None:
    sku = await InventoryRepository(db).get_sku(sku_id)
    if sku is None:
        return None
    return InventoryLevelRead(sku_id=sku.id, sku_code=sku.sku_code, stock=sku.stock)


async def list_adjustments(
    db: AsyncSession, sku_id: int, page: PageParams
) -> Page[InventoryAdjustmentRead] | None:
    repository = InventoryRepository(db)
    if await repository.get_sku(sku_id) is None:
        return None
    rows = await repository.list_adjustments(
        sku_id, offset=page.offset, limit=page.limit
    )
    total = await repository.count_adjustments(sku_id)
    return Page[InventoryAdjustmentRead](
        items=[InventoryAdjustmentRead.model_validate(row) for row in rows],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


async def adjust_inventory(
    db: AsyncSession,
    redis: Redis | None,
    sku_id: int,
    payload: InventoryAdjustmentCreate,
    adjusted_by_admin_id: int | None = None,
) -> InventoryAdjustmentRead | None:
    repository = InventoryRepository(db)
    sku = await repository.get_sku_for_update(sku_id)
    if sku is None:
        return None

    quantity_before = sku.stock
    quantity_after = quantity_before + payload.quantity_delta
    if quantity_after < 0:
        await db.rollback()
        raise BadRequestError("Inventory cannot be negative")
    if quantity_after > MAX_STOCK:
        await db.rollback()
        raise BadRequestError("Inventory exceeds the supported maximum")

    adjustment = InventoryAdjustmentModel(
        sku_id=sku_id,
        quantity_delta=payload.quantity_delta,
        quantity_before=quantity_before,
        quantity_after=quantity_after,
        reason=payload.reason,
        adjusted_by_admin_id=adjusted_by_admin_id,
    )
    async with UnitOfWork(db):
        sku.stock = quantity_after
        await repository.add_adjustment(adjustment)

    await db.refresh(adjustment)
    await bump_catalog_cache_version(redis)
    return InventoryAdjustmentRead.model_validate(adjustment)
