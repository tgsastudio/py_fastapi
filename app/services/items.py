from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.item import ItemModel
from app.schemas.item import ItemCreate, ItemRead


async def create_item(db: AsyncSession, item: ItemCreate) -> ItemRead:
    db_item = ItemModel(**item.model_dump())
    db.add(db_item)
    await db.commit()
    await db.refresh(db_item)
    return ItemRead.model_validate(db_item)


async def list_items(db: AsyncSession) -> list[ItemRead]:
    result = await db.execute(select(ItemModel).order_by(ItemModel.id))
    return [ItemRead.model_validate(item) for item in result.scalars().all()]


async def get_item(db: AsyncSession, item_id: int) -> ItemRead | None:
    db_item = await db.get(ItemModel, item_id)
    if db_item is None:
        return None

    return ItemRead.model_validate(db_item)


async def update_item(
    db: AsyncSession,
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
    return ItemRead.model_validate(db_item)


async def delete_item(db: AsyncSession, item_id: int) -> bool:
    db_item = await db.get(ItemModel, item_id)
    if db_item is None:
        return False

    await db.delete(db_item)
    await db.commit()
    return True
