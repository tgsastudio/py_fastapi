from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.repository import BaseRepository
from app.modules.catalog.models import (
    AttributeModel,
    AttributeValueModel,
    CategoryModel,
    ProductModel,
    SkuAttributeValueModel,
    SkuModel,
)


class CategoryRepository(BaseRepository[CategoryModel]):
    model = CategoryModel

    async def list_active(self) -> Sequence[CategoryModel]:
        statement = (
            select(CategoryModel)
            .where(CategoryModel.is_active.is_(True))
            .order_by(CategoryModel.id)
        )
        result = await self.session.execute(statement)
        return result.scalars().all()


class ProductRepository(BaseRepository[ProductModel]):
    model = ProductModel

    async def get_detail(self, product_id: int) -> ProductModel | None:
        statement = (
            select(ProductModel)
            .options(
                selectinload(ProductModel.skus).selectinload(
                    SkuModel.sku_attribute_values
                ),
                selectinload(ProductModel.skus)
                .selectinload(SkuModel.sku_attribute_values)
                .selectinload(SkuAttributeValueModel.attribute_value),
            )
            .where(ProductModel.id == product_id)
        )
        result = await self.session.execute(statement)
        return result.scalars().unique().one_or_none()


class AttributeRepository(BaseRepository[AttributeModel]):
    model = AttributeModel

    async def list_all(self) -> Sequence[AttributeModel]:
        statement = select(AttributeModel).order_by(AttributeModel.id)
        result = await self.session.execute(statement)
        return result.scalars().all()

    async def get_with_values(self, attribute_id: int) -> AttributeModel | None:
        statement = (
            select(AttributeModel)
            .options(selectinload(AttributeModel.values))
            .where(AttributeModel.id == attribute_id)
        )
        result = await self.session.execute(statement)
        return result.scalars().unique().one_or_none()


class AttributeValueRepository(BaseRepository[AttributeValueModel]):
    model = AttributeValueModel

    async def list_by_ids(self, ids: Sequence[int]) -> Sequence[AttributeValueModel]:
        if not ids:
            return []
        statement = select(AttributeValueModel).where(AttributeValueModel.id.in_(ids))
        result = await self.session.execute(statement)
        return result.scalars().all()


class SkuRepository(BaseRepository[SkuModel]):
    model = SkuModel

    async def get_detail(self, sku_id: int) -> SkuModel | None:
        statement = (
            select(SkuModel)
            .options(
                selectinload(SkuModel.sku_attribute_values).selectinload(
                    SkuAttributeValueModel.attribute_value
                )
            )
            .where(SkuModel.id == sku_id)
        )
        result = await self.session.execute(statement)
        return result.scalars().unique().one_or_none()
