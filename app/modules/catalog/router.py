from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Response, status

from app.api.deps import RedisDep, SessionDep, require_admin_scopes
from app.core.exceptions import NotFoundError
from app.core.pagination import Page, PageParamsDep
from app.modules.catalog import service as catalog_service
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

router = APIRouter(prefix="/catalog", tags=["catalog"])
admin_router = APIRouter(prefix="/admin/catalog", tags=["admin-catalog"])

WRITE_DEPENDENCIES = [Depends(require_admin_scopes("catalog:write"))]
# 限制路徑參數不超過 PostgreSQL 32-bit INT 上限，於驗證層攔截超大 ID 避免 DB 溢位回傳 500
_PG_INT_MAX = 2_147_483_647
CategoryIdPath = Annotated[int, Path(ge=1, le=_PG_INT_MAX, description="分類 ID")]
AttributeIdPath = Annotated[int, Path(ge=1, le=_PG_INT_MAX, description="規格屬性 ID")]
ProductIdPath = Annotated[int, Path(ge=1, le=_PG_INT_MAX, description="商品 ID")]
SkuIdPath = Annotated[int, Path(ge=1, le=_PG_INT_MAX, description="SKU ID")]

CREATED = "已建立。"
UPDATED = "已更新。"
DELETED = "已刪除。"
LISTED = "查詢結果。"
VALIDATION_FAILED = "請求內容驗證失敗。"
NOT_FOUND_MESSAGE = "資源不存在。"


def _responses(
    success_code: int,
    description: str,
    *,
    not_found: bool = False,
) -> dict[int | str, dict[str, Any]]:
    """統一組出中文回應說明，避免 FastAPI 預設英文。

    FastAPI 對所有端點都會補上 422，因此一律覆寫為中文說明。
    """
    responses: dict[int | str, dict[str, Any]] = {
        success_code: {"description": description},
        422: {"description": VALIDATION_FAILED},
    }
    if not_found:
        responses[404] = {"description": NOT_FOUND_MESSAGE}
    return responses


@router.get(
    "/categories",
    response_model=list[CategoryTreeRead],
    summary="以樹狀結構取得分類",
    response_description=LISTED,
)
async def list_categories(db: SessionDep, redis: RedisDep) -> list[CategoryTreeRead]:
    return await catalog_service.list_categories(db, redis=redis)


@admin_router.post(
    "/categories",
    dependencies=WRITE_DEPENDENCIES,
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
    summary="建立分類",
    responses=_responses(status.HTTP_201_CREATED, CREATED),
)
async def create_category(
    payload: CategoryCreate, db: SessionDep, redis: RedisDep
) -> CategoryRead:
    return await catalog_service.create_category(db, payload, redis=redis)


@admin_router.patch(
    "/categories/{category_id}",
    dependencies=WRITE_DEPENDENCIES,
    response_model=CategoryRead,
    summary="更新分類",
    responses=_responses(status.HTTP_200_OK, UPDATED, not_found=True),
)
async def update_category(
    category_id: CategoryIdPath,
    payload: CategoryUpdate,
    db: SessionDep,
    redis: RedisDep,
) -> CategoryRead:
    updated = await catalog_service.update_category(
        db, category_id, payload, redis=redis
    )
    if updated is None:
        raise NotFoundError("Category not found")
    return updated


@admin_router.delete(
    "/categories/{category_id}",
    dependencies=WRITE_DEPENDENCIES,
    status_code=status.HTTP_204_NO_CONTENT,
    summary="刪除分類",
    responses=_responses(status.HTTP_204_NO_CONTENT, DELETED, not_found=True),
)
async def delete_category(
    category_id: CategoryIdPath, db: SessionDep, redis: RedisDep
) -> Response:
    deleted = await catalog_service.delete_category(db, category_id, redis=redis)
    if not deleted:
        raise NotFoundError("Category not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/attributes",
    response_model=list[AttributeRead],
    summary="取得規格屬性定義列表",
    response_description=LISTED,
)
async def list_attributes(db: SessionDep, redis: RedisDep) -> list[AttributeRead]:
    return await catalog_service.list_attributes(db, redis=redis)


@admin_router.post(
    "/attributes",
    dependencies=WRITE_DEPENDENCIES,
    response_model=AttributeRead,
    status_code=status.HTTP_201_CREATED,
    summary="建立規格屬性定義",
    responses=_responses(status.HTTP_201_CREATED, CREATED),
)
async def create_attribute(
    payload: AttributeCreate, db: SessionDep, redis: RedisDep
) -> AttributeRead:
    return await catalog_service.create_attribute(db, payload, redis=redis)


@router.get(
    "/attributes/{attribute_id}/values",
    response_model=list[AttributeValueRead],
    summary="取得規格屬性值列表",
    responses=_responses(status.HTTP_200_OK, LISTED, not_found=True),
)
async def list_attribute_values(
    attribute_id: AttributeIdPath, db: SessionDep
) -> list[AttributeValueRead]:
    return await catalog_service.list_attribute_values(db, attribute_id)


@admin_router.post(
    "/attributes/{attribute_id}/values",
    dependencies=WRITE_DEPENDENCIES,
    response_model=AttributeValueRead,
    status_code=status.HTTP_201_CREATED,
    summary="建立規格屬性值",
    responses=_responses(status.HTTP_201_CREATED, CREATED, not_found=True),
)
async def create_attribute_value(
    attribute_id: AttributeIdPath,
    payload: AttributeValueCreate,
    db: SessionDep,
    redis: RedisDep,
) -> AttributeValueRead:
    return await catalog_service.create_attribute_value(
        db, attribute_id, payload, redis=redis
    )


@router.get(
    "/products",
    response_model=Page[ProductRead],
    summary="取得商品列表",
    responses=_responses(status.HTTP_200_OK, LISTED),
)
async def list_products(
    db: SessionDep, redis: RedisDep, page: PageParamsDep
) -> Page[ProductRead]:
    return await catalog_service.list_products(db, page, redis=redis)


@admin_router.post(
    "/products",
    dependencies=WRITE_DEPENDENCIES,
    response_model=ProductRead,
    status_code=status.HTTP_201_CREATED,
    summary="建立商品",
    responses=_responses(status.HTTP_201_CREATED, CREATED),
)
async def create_product(
    payload: ProductCreate, db: SessionDep, redis: RedisDep
) -> ProductRead:
    return await catalog_service.create_product(db, payload, redis=redis)


@router.get(
    "/products/{product_id}",
    response_model=ProductDetailRead,
    summary="取得商品詳情（含 SKU）",
    responses=_responses(
        status.HTTP_200_OK,
        "商品詳情，含其 SKU 列表。",
        not_found=True,
    ),
)
async def get_product(
    product_id: ProductIdPath, db: SessionDep, redis: RedisDep
) -> ProductDetailRead:
    product = await catalog_service.get_product(db, product_id, redis=redis)
    if product is None:
        raise NotFoundError("Product not found")
    return product


@admin_router.patch(
    "/products/{product_id}",
    dependencies=WRITE_DEPENDENCIES,
    response_model=ProductRead,
    summary="更新商品",
    responses=_responses(status.HTTP_200_OK, UPDATED, not_found=True),
)
async def update_product(
    product_id: ProductIdPath, payload: ProductUpdate, db: SessionDep, redis: RedisDep
) -> ProductRead:
    updated = await catalog_service.update_product(db, product_id, payload, redis=redis)
    if updated is None:
        raise NotFoundError("Product not found")
    return updated


@admin_router.delete(
    "/products/{product_id}",
    dependencies=WRITE_DEPENDENCIES,
    status_code=status.HTTP_204_NO_CONTENT,
    summary="刪除商品（連帶刪除 SKU）",
    responses=_responses(status.HTTP_204_NO_CONTENT, DELETED, not_found=True),
)
async def delete_product(
    product_id: ProductIdPath, db: SessionDep, redis: RedisDep
) -> Response:
    deleted = await catalog_service.delete_product(db, product_id, redis=redis)
    if not deleted:
        raise NotFoundError("Product not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/products/{product_id}/skus",
    response_model=list[SkuRead],
    summary="取得商品的 SKU 列表",
    responses=_responses(status.HTTP_200_OK, LISTED, not_found=True),
)
async def list_skus(product_id: ProductIdPath, db: SessionDep) -> list[SkuRead]:
    return await catalog_service.list_skus(db, product_id)


@admin_router.post(
    "/products/{product_id}/skus",
    dependencies=WRITE_DEPENDENCIES,
    response_model=SkuRead,
    status_code=status.HTTP_201_CREATED,
    summary="建立 SKU",
    responses=_responses(status.HTTP_201_CREATED, CREATED, not_found=True),
)
async def create_sku(
    product_id: ProductIdPath, payload: SkuCreate, db: SessionDep, redis: RedisDep
) -> SkuRead:
    return await catalog_service.create_sku(db, product_id, payload, redis=redis)


@router.get(
    "/skus/{sku_id}",
    response_model=SkuRead,
    summary="取得單一 SKU",
    responses=_responses(status.HTTP_200_OK, "SKU 詳情。", not_found=True),
)
async def get_sku(sku_id: SkuIdPath, db: SessionDep) -> SkuRead:
    sku = await catalog_service.get_sku(db, sku_id)
    if sku is None:
        raise NotFoundError("SKU not found")
    return sku


@admin_router.patch(
    "/skus/{sku_id}",
    dependencies=WRITE_DEPENDENCIES,
    response_model=SkuRead,
    summary="更新 SKU",
    responses=_responses(status.HTTP_200_OK, UPDATED, not_found=True),
)
async def update_sku(
    sku_id: SkuIdPath, payload: SkuUpdate, db: SessionDep, redis: RedisDep
) -> SkuRead:
    updated = await catalog_service.update_sku(db, sku_id, payload, redis=redis)
    if updated is None:
        raise NotFoundError("SKU not found")
    return updated


@admin_router.delete(
    "/skus/{sku_id}",
    dependencies=WRITE_DEPENDENCIES,
    status_code=status.HTTP_204_NO_CONTENT,
    summary="刪除 SKU",
    responses=_responses(status.HTTP_204_NO_CONTENT, DELETED, not_found=True),
)
async def delete_sku(sku_id: SkuIdPath, db: SessionDep, redis: RedisDep) -> Response:
    deleted = await catalog_service.delete_sku(db, sku_id, redis=redis)
    if not deleted:
        raise NotFoundError("SKU not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
