from fastapi import APIRouter, Response, status

from app.api.deps import RedisDep, SessionDep
from app.core.exceptions import NotFoundError
from app.schemas.item import ItemCreate, ItemRead
from app.services import items as item_service

router = APIRouter(prefix="/items", tags=["items"])


@router.post("", response_model=ItemRead, status_code=status.HTTP_201_CREATED)
async def create_item(
    item: ItemCreate,
    db: SessionDep,
    redis: RedisDep,
):
    return await item_service.create_item(db, redis, item)


@router.get("", response_model=list[ItemRead])
async def list_items(
    db: SessionDep,
    redis: RedisDep,
):
    return await item_service.list_items(db, redis)


@router.get("/{item_id}", response_model=ItemRead)
async def get_item(
    item_id: int,
    db: SessionDep,
    redis: RedisDep,
):
    item = await item_service.get_item(db, redis, item_id)
    if item is None:
        raise NotFoundError("Item not found")
    return item


@router.put("/{item_id}", response_model=ItemRead)
async def update_item(
    item_id: int,
    item: ItemCreate,
    db: SessionDep,
    redis: RedisDep,
):
    updated_item = await item_service.update_item(db, redis, item_id, item)
    if updated_item is None:
        raise NotFoundError("Item not found")
    return updated_item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(
    item_id: int,
    db: SessionDep,
    redis: RedisDep,
):
    deleted = await item_service.delete_item(db, redis, item_id)
    if not deleted:
        raise NotFoundError("Item not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
