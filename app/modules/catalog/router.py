from fastapi import APIRouter, Response, status

from app.api.deps import SessionDep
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


@router.get(
    "/categories",
    response_model=list[CategoryTreeRead],
    summary="List categories as a tree",
)
async def list_categories(db: SessionDep) -> list[CategoryTreeRead]:
    return await catalog_service.list_categories(db)


@router.post(
    "/categories",
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a category",
)
async def create_category(payload: CategoryCreate, db: SessionDep) -> CategoryRead:
    return await catalog_service.create_category(db, payload)


@router.patch(
    "/categories/{category_id}",
    response_model=CategoryRead,
    summary="Update a category",
)
async def update_category(
    category_id: int, payload: CategoryUpdate, db: SessionDep
) -> CategoryRead:
    updated = await catalog_service.update_category(db, category_id, payload)
    if updated is None:
        raise NotFoundError("Category not found")
    return updated


@router.delete(
    "/categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a category",
)
async def delete_category(category_id: int, db: SessionDep) -> Response:
    deleted = await catalog_service.delete_category(db, category_id)
    if not deleted:
        raise NotFoundError("Category not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/attributes",
    response_model=list[AttributeRead],
    summary="List attribute definitions",
)
async def list_attributes(db: SessionDep) -> list[AttributeRead]:
    return await catalog_service.list_attributes(db)


@router.post(
    "/attributes",
    response_model=AttributeRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create an attribute definition",
)
async def create_attribute(payload: AttributeCreate, db: SessionDep) -> AttributeRead:
    return await catalog_service.create_attribute(db, payload)


@router.get(
    "/attributes/{attribute_id}/values",
    response_model=list[AttributeValueRead],
    summary="List attribute values",
)
async def list_attribute_values(
    attribute_id: int, db: SessionDep
) -> list[AttributeValueRead]:
    return await catalog_service.list_attribute_values(db, attribute_id)


@router.post(
    "/attributes/{attribute_id}/values",
    response_model=AttributeValueRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create an attribute value",
)
async def create_attribute_value(
    attribute_id: int, payload: AttributeValueCreate, db: SessionDep
) -> AttributeValueRead:
    return await catalog_service.create_attribute_value(db, attribute_id, payload)


@router.get(
    "/products",
    response_model=Page[ProductRead],
    summary="List products",
)
async def list_products(db: SessionDep, page: PageParamsDep) -> Page[ProductRead]:
    return await catalog_service.list_products(db, page)


@router.post(
    "/products",
    response_model=ProductRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a product",
)
async def create_product(payload: ProductCreate, db: SessionDep) -> ProductRead:
    return await catalog_service.create_product(db, payload)


@router.get(
    "/products/{product_id}",
    response_model=ProductDetailRead,
    summary="Get product detail (with SKUs)",
)
async def get_product(product_id: int, db: SessionDep) -> ProductDetailRead:
    product = await catalog_service.get_product(db, product_id)
    if product is None:
        raise NotFoundError("Product not found")
    return product


@router.patch(
    "/products/{product_id}",
    response_model=ProductRead,
    summary="Update a product",
)
async def update_product(
    product_id: int, payload: ProductUpdate, db: SessionDep
) -> ProductRead:
    updated = await catalog_service.update_product(db, product_id, payload)
    if updated is None:
        raise NotFoundError("Product not found")
    return updated


@router.delete(
    "/products/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a product (cascade SKUs)",
)
async def delete_product(product_id: int, db: SessionDep) -> Response:
    deleted = await catalog_service.delete_product(db, product_id)
    if not deleted:
        raise NotFoundError("Product not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/products/{product_id}/skus",
    response_model=list[SkuRead],
    summary="List SKUs of a product",
)
async def list_skus(product_id: int, db: SessionDep) -> list[SkuRead]:
    return await catalog_service.list_skus(db, product_id)


@router.post(
    "/products/{product_id}/skus",
    response_model=SkuRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a SKU",
)
async def create_sku(product_id: int, payload: SkuCreate, db: SessionDep) -> SkuRead:
    return await catalog_service.create_sku(db, product_id, payload)


@router.get(
    "/skus/{sku_id}",
    response_model=SkuRead,
    summary="Get a SKU",
)
async def get_sku(sku_id: int, db: SessionDep) -> SkuRead:
    sku = await catalog_service.get_sku(db, sku_id)
    if sku is None:
        raise NotFoundError("SKU not found")
    return sku


@router.patch(
    "/skus/{sku_id}",
    response_model=SkuRead,
    summary="Update a SKU",
)
async def update_sku(sku_id: int, payload: SkuUpdate, db: SessionDep) -> SkuRead:
    updated = await catalog_service.update_sku(db, sku_id, payload)
    if updated is None:
        raise NotFoundError("SKU not found")
    return updated


@router.delete(
    "/skus/{sku_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a SKU",
)
async def delete_sku(sku_id: int, db: SessionDep) -> Response:
    deleted = await catalog_service.delete_sku(db, sku_id)
    if not deleted:
        raise NotFoundError("SKU not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
