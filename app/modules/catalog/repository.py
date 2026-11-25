from collections.abc import Sequence

from sqlalchemy import func, select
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

    async def list_active(
        self, *, offset: int = 0, limit: int = 100
    ) -> Sequence[ProductModel]:
        statement = (
            select(ProductModel)
            .where(ProductModel.is_active.is_(True))
            .order_by(ProductModel.id)
            .offset(offset)
            .limit(limit)
        )
        result = await self.session.execute(statement)
        return result.scalars().all()

    async def count_active(self) -> int:
        statement = (
            select(func.count())
            .select_from(ProductModel)
            .where(ProductModel.is_active.is_(True))
        )
        result = await self.session.execute(statement)
        return int(result.scalar_one())

    async def get_detail(self, product_id: int) -> ProductModel | None:
        """預先載入商品與其 SKU／規格值（使用 selectinload 避免非同步環境 N+1 與 lazy-load 錯誤）。"""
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

    async def get_active_detail(self, product_id: int) -> ProductModel | None:
        """前台公開查詢專用：僅回傳上架中（is_active=True）的商品詳情與關聯資料。"""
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
            .where(
                ProductModel.id == product_id,
                ProductModel.is_active.is_(True),
            )
        )
        result = await self.session.execute(statement)
        return result.scalars().unique().one_or_none()


class AttributeRepository(BaseRepository[AttributeModel]):
    model = AttributeModel

    async def list_all(self) -> Sequence[AttributeModel]:
        statement = select(AttributeModel).order_by(AttributeModel.id)
        result = await self.session.execute(statement)
        return result.scalars().all()

    async def list_active(self) -> Sequence[AttributeModel]:
        statement = (
            select(AttributeModel)
            .where(AttributeModel.is_active.is_(True))
            .order_by(AttributeModel.id)
        )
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

    async def get_active_with_values(self, attribute_id: int) -> AttributeModel | None:
        statement = (
            select(AttributeModel)
            .options(selectinload(AttributeModel.values))
            .where(
                AttributeModel.id == attribute_id,
                AttributeModel.is_active.is_(True),
            )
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

    async def get_active_detail(self, sku_id: int) -> SkuModel | None:
        """前台公開查詢專用：SKU 與其所屬商品必須同時為上架狀態，防止下架商品透過 SKU 外洩。"""
        statement = (
            select(SkuModel)
            .join(ProductModel, SkuModel.product_id == ProductModel.id)
            .options(
                selectinload(SkuModel.sku_attribute_values).selectinload(
                    SkuAttributeValueModel.attribute_value
                )
            )
            .where(
                SkuModel.id == sku_id,
                SkuModel.is_active.is_(True),
                ProductModel.is_active.is_(True),
            )
        )
        result = await self.session.execute(statement)
        return result.scalars().unique().one_or_none()
