from collections.abc import Sequence

from sqlalchemy import func, select

from app.db.repository import BaseRepository
from app.modules.catalog.models import SkuModel
from app.modules.inventory.models import InventoryAdjustmentModel


class InventoryRepository(BaseRepository[InventoryAdjustmentModel]):
    model = InventoryAdjustmentModel

    async def get_sku(self, sku_id: int) -> SkuModel | None:
        return await self.session.get(SkuModel, sku_id)

    async def get_sku_for_update(self, sku_id: int) -> SkuModel | None:
        """鎖定目標 SKU 資料列（SELECT ... FOR UPDATE），防止高併發庫存異動產生超賣或覆寫。"""
        statement = select(SkuModel).where(SkuModel.id == sku_id).with_for_update()
        result = await self.session.execute(statement)
        return result.scalars().one_or_none()

    async def add_adjustment(
        self, adjustment: InventoryAdjustmentModel
    ) -> InventoryAdjustmentModel:
        return await self.add(adjustment)

    async def list_adjustments(
        self, sku_id: int, *, offset: int, limit: int
    ) -> Sequence[InventoryAdjustmentModel]:
        statement = (
            select(InventoryAdjustmentModel)
            .where(InventoryAdjustmentModel.sku_id == sku_id)
            .order_by(
                InventoryAdjustmentModel.created_at.desc(),
                InventoryAdjustmentModel.id.desc(),
            )
            .offset(offset)
            .limit(limit)
        )
        result = await self.session.execute(statement)
        return result.scalars().all()

    async def count_adjustments(self, sku_id: int) -> int:
        statement = (
            select(func.count())
            .select_from(InventoryAdjustmentModel)
            .where(InventoryAdjustmentModel.sku_id == sku_id)
        )
        result = await self.session.execute(statement)
        return int(result.scalar_one())
