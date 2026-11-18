import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.core.pagination import Page, PageParams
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


# ── 分類 ──────────────────────────────────────────────
async def list_categories(db: AsyncSession) -> list[CategoryTreeRead]:
    result = await db.execute(
        select(CategoryModel)
        .where(CategoryModel.is_active.is_(True))
        .order_by(CategoryModel.id)
    )
    nodes: dict[int, CategoryTreeRead] = {
        n.id: CategoryTreeRead(
            id=n.id,
            name=n.name,
            parent_id=n.parent_id,
            is_active=n.is_active,
            created_at=n.created_at,
            updated_at=n.updated_at,
        )
        for n in result.scalars().all()
    }
    roots: list[CategoryTreeRead] = []
    for node in nodes.values():
        if node.parent_id and node.parent_id in nodes:
            nodes[node.parent_id].children.append(node)
        else:
            roots.append(node)
    return roots


async def create_category(db: AsyncSession, payload: CategoryCreate) -> CategoryRead:
    if payload.parent_id is not None:
        parent = await CategoryRepository(db).get(payload.parent_id)
        if parent is None:
            raise BadRequestError("Parent category does not exist")
    model = CategoryModel(**payload.model_dump())
    async with UnitOfWork(db):
        await CategoryRepository(db).add(model)
    await db.refresh(model)
    return CategoryRead.model_validate(model)


async def update_category(
    db: AsyncSession, category_id: int, payload: CategoryUpdate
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
    await db.refresh(model)
    return CategoryRead.model_validate(model)


async def delete_category(db: AsyncSession, category_id: int) -> bool:
    repository = CategoryRepository(db)
    model = await repository.get(category_id)
    if model is None:
        return False
    async with UnitOfWork(db):
        await repository.delete(model)
    return True


# ── 規格屬性 ───────────────────────────────────────────
async def list_attributes(db: AsyncSession) -> list[AttributeRead]:
    result = await db.execute(select(AttributeModel).order_by(AttributeModel.id))
    return [AttributeRead.model_validate(r) for r in result.scalars().all()]


async def create_attribute(db: AsyncSession, payload: AttributeCreate) -> AttributeRead:
    model = AttributeModel(**payload.model_dump())
    async with UnitOfWork(db):
        await AttributeRepository(db).add(model)
    await db.refresh(model)
    return AttributeRead.model_validate(model)


async def list_attribute_values(
    db: AsyncSession, attribute_id: int
) -> list[AttributeValueRead]:
    attribute = await AttributeRepository(db).get_with_values(attribute_id)
    if attribute is None:
        raise NotFoundError("Attribute not found")
    return [AttributeValueRead.model_validate(v) for v in attribute.values]


async def create_attribute_value(
    db: AsyncSession, attribute_id: int, payload: AttributeValueCreate
) -> AttributeValueRead:
    attribute = await AttributeRepository(db).get(attribute_id)
    if attribute is None:
        raise NotFoundError("Attribute not found")
    model = AttributeValueModel(attribute_id=attribute_id, **payload.model_dump())
    async with UnitOfWork(db):
        await AttributeValueRepository(db).add(model)
    await db.refresh(model)
    return AttributeValueRead.model_validate(model)


# ── 產品 ───────────────────────────────────────────────
def _sku_read(sku: SkuModel) -> SkuRead:
    attribute_values = [
        AttributeValueRead.model_validate(sav.attribute_value)
        for sav in sku.sku_attribute_values
    ]
    data = SkuRead.model_validate(sku)
    return data.model_copy(update={"attribute_values": attribute_values})


def _product_read(product: ProductModel) -> ProductRead:
    return ProductRead.model_validate(product)


def _product_detail_read(product: ProductModel) -> ProductDetailRead:
    return ProductDetailRead(
        **ProductRead.model_validate(product).model_dump(),
        skus=[_sku_read(s) for s in product.skus],
    )


async def list_products(db: AsyncSession, page: PageParams) -> Page[ProductRead]:
    repository = ProductRepository(db)
    rows = await repository.list(offset=page.offset, limit=page.limit)
    total = await repository.count()
    return Page[ProductRead](
        items=[_product_read(r) for r in rows],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


async def create_product(db: AsyncSession, payload: ProductCreate) -> ProductRead:
    repository = ProductRepository(db)
    if payload.category_id is not None:
        category = await CategoryRepository(db).get(payload.category_id)
        if category is None:
            raise BadRequestError("Category does not exist")
    model = ProductModel(**payload.model_dump())
    async with UnitOfWork(db):
        await repository.add(model)
    await db.refresh(model)
    return ProductRead.model_validate(model)


async def get_product(db: AsyncSession, product_id: int) -> ProductDetailRead | None:
    product = await ProductRepository(db).get_detail(product_id)
    if product is None:
        return None
    return _product_detail_read(product)


async def update_product(
    db: AsyncSession, product_id: int, payload: ProductUpdate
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
    await db.refresh(model)
    return ProductRead.model_validate(model)


async def delete_product(db: AsyncSession, product_id: int) -> bool:
    repository = ProductRepository(db)
    model = await repository.get(product_id)
    if model is None:
        return False
    async with UnitOfWork(db):
        await repository.delete(model)
    return True


# ── SKU ────────────────────────────────────────────────
async def list_skus(db: AsyncSession, product_id: int) -> list[SkuRead]:
    repository = ProductRepository(db)
    product = await repository.get_detail(product_id)
    if product is None:
        raise NotFoundError("Product not found")
    return [_sku_read(s) for s in product.skus]


async def create_sku(db: AsyncSession, product_id: int, payload: SkuCreate) -> SkuRead:
    product = await ProductRepository(db).get(product_id)
    if product is None:
        raise NotFoundError("Product not found")
    value_ids = payload.attribute_value_ids
    value_repo = AttributeValueRepository(db)
    attribute_values = list(await value_repo.list_by_ids(value_ids))
    if len(attribute_values) != len(set(value_ids)):
        raise BadRequestError("Some attribute values do not exist")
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
    sku = await SkuRepository(db).get_detail(model.id)
    if sku is None:
        raise BadRequestError("Failed to create sku")
    return _sku_read(sku)


async def get_sku(db: AsyncSession, sku_id: int) -> SkuRead | None:
    sku = await SkuRepository(db).get_detail(sku_id)
    if sku is None:
        return None
    return _sku_read(sku)


async def update_sku(
    db: AsyncSession, sku_id: int, payload: SkuUpdate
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
    sku = await repository.get_detail(sku_id)
    if sku is None:
        return None
    await db.refresh(sku, ["sku_attribute_values"])
    return _sku_read(sku)


async def delete_sku(db: AsyncSession, sku_id: int) -> bool:
    repository = SkuRepository(db)
    model = await repository.get_detail(sku_id)
    if model is None:
        return False
    async with UnitOfWork(db):
        await repository.delete(model)
    return True
