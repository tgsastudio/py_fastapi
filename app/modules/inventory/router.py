from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from app.api.deps import CurrentAdminDep, RedisDep, SessionDep, require_admin_scopes
from app.api.schemas import error_example, error_response
from app.core.exceptions import NotFoundError, UnauthorizedError
from app.core.pagination import Page, PageParamsDep
from app.modules.inventory import service as inventory_service
from app.modules.inventory.schemas import (
    InventoryAdjustmentCreate,
    InventoryAdjustmentRead,
    InventoryLevelRead,
)

router = APIRouter(prefix="/admin/inventory", tags=["admin-inventory"])
READ_DEPENDENCIES = [Depends(require_admin_scopes("inventory:read"))]
WRITE_DEPENDENCIES = [Depends(require_admin_scopes("inventory:write"))]
NOT_FOUND_RESPONSE = error_response(
    "SKU 不存在。", example=error_example("not_found", "SKU not found")
)
SkuIdPath = Annotated[int, Path(ge=1, le=2_147_483_647, description="SKU ID")]


@router.get(
    "/skus/{sku_id}",
    dependencies=READ_DEPENDENCIES,
    response_model=InventoryLevelRead,
    summary="查詢 SKU 庫存",
    responses={404: NOT_FOUND_RESPONSE},
)
async def get_inventory(sku_id: SkuIdPath, db: SessionDep) -> InventoryLevelRead:
    inventory = await inventory_service.get_inventory(db, sku_id)
    if inventory is None:
        raise NotFoundError("SKU not found")
    return inventory


@router.get(
    "/skus/{sku_id}/adjustments",
    dependencies=READ_DEPENDENCIES,
    response_model=Page[InventoryAdjustmentRead],
    summary="查詢 SKU 庫存異動紀錄",
    responses={404: NOT_FOUND_RESPONSE},
)
async def list_adjustments(
    sku_id: SkuIdPath, db: SessionDep, page: PageParamsDep
) -> Page[InventoryAdjustmentRead]:
    adjustments = await inventory_service.list_adjustments(db, sku_id, page)
    if adjustments is None:
        raise NotFoundError("SKU not found")
    return adjustments


@router.post(
    "/skus/{sku_id}/adjustments",
    dependencies=WRITE_DEPENDENCIES,
    response_model=InventoryAdjustmentRead,
    status_code=status.HTTP_201_CREATED,
    summary="調整 SKU 庫存",
    responses={
        400: error_response(
            "庫存不可小於零或超過支援上限。",
            example=error_example("bad_request", "Inventory cannot be negative"),
        ),
        404: NOT_FOUND_RESPONSE,
    },
)
async def adjust_inventory(
    sku_id: SkuIdPath,
    payload: InventoryAdjustmentCreate,
    current_admin: CurrentAdminDep,
    db: SessionDep,
    redis: RedisDep,
) -> InventoryAdjustmentRead:
    try:
        admin_id = int(current_admin.subject)
    except (ValueError, TypeError) as exc:
        raise UnauthorizedError("Invalid administrator identifier") from exc

    adjustment = await inventory_service.adjust_inventory(
        db,
        redis,
        sku_id,
        payload,
        adjusted_by_admin_id=admin_id,
    )
    if adjustment is None:
        raise NotFoundError("SKU not found")
    return adjustment
