import unittest
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError
from app.core.pagination import PageParams
from app.modules.catalog.models import SkuModel
from app.modules.inventory import service
from app.modules.inventory.models import InventoryAdjustmentModel
from app.modules.inventory.repository import InventoryRepository
from app.modules.inventory.schemas import InventoryAdjustmentCreate


def make_sku(*, sku_id: int = 1, sku_code: str = "SKU-001", stock: int = 10):
    return SkuModel(
        id=sku_id,
        product_id=1,
        sku_code=sku_code,
        price=100,
        stock=stock,
        is_active=True,
    )


class InventoryServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = AsyncMock(spec=AsyncSession)

    def test_adjustment_schema_rejects_zero_delta(self):
        with self.assertRaises(ValidationError):
            InventoryAdjustmentCreate(quantity_delta=0, reason="correction")

    async def test_repository_locks_sku_for_inventory_adjustment(self):
        result = unittest.mock.MagicMock()
        result.scalars.return_value.one_or_none.return_value = make_sku()
        self.db.execute.return_value = result

        sku = await InventoryRepository(self.db).get_sku_for_update(1)

        self.assertIsNotNone(sku)
        statement = self.db.execute.await_args.args[0]
        self.assertIn("FOR UPDATE", str(statement).upper())

    async def test_get_inventory_returns_current_sku_stock(self):
        sku = make_sku(stock=7)
        with patch(
            "app.modules.inventory.service.InventoryRepository"
        ) as repository_cls:
            repository_cls.return_value.get_sku = AsyncMock(return_value=sku)

            result = await service.get_inventory(self.db, sku.id)

        self.assertEqual(result.sku_id, sku.id)
        self.assertEqual(result.sku_code, sku.sku_code)
        self.assertEqual(result.stock, 7)

    async def test_get_inventory_returns_none_for_missing_sku(self):
        with patch(
            "app.modules.inventory.service.InventoryRepository"
        ) as repository_cls:
            repository_cls.return_value.get_sku = AsyncMock(return_value=None)

            result = await service.get_inventory(self.db, 999)

        self.assertIsNone(result)

    async def test_adjust_inventory_updates_stock_and_writes_audit(self):
        sku = make_sku(stock=10)
        order: list[str] = []

        async def add_adjustment(record: InventoryAdjustmentModel) -> None:
            record.id = 5
            record.created_at = datetime.now(UTC)

        self.db.commit.side_effect = lambda: order.append("commit")
        payload = InventoryAdjustmentCreate(quantity_delta=4, reason=" restock ")
        with (
            patch(
                "app.modules.inventory.service.InventoryRepository"
            ) as repository_cls,
            patch(
                "app.modules.inventory.service.bump_catalog_cache_version",
                new=AsyncMock(side_effect=lambda _redis: order.append("invalidate")),
            ) as bump_cache,
        ):
            repository = repository_cls.return_value
            repository.get_sku_for_update = AsyncMock(return_value=sku)
            repository.add_adjustment = AsyncMock(side_effect=add_adjustment)

            result = await service.adjust_inventory(
                self.db, None, sku.id, payload, adjusted_by_admin_id=8
            )

        self.assertEqual(sku.stock, 14)
        self.assertEqual(result.quantity_delta, 4)
        self.assertEqual(result.quantity_before, 10)
        self.assertEqual(result.quantity_after, 14)
        self.assertEqual(result.reason, "restock")
        self.assertEqual(result.adjusted_by_admin_id, 8)
        repository.get_sku_for_update.assert_awaited_once_with(sku.id)
        repository.add_adjustment.assert_awaited_once()
        self.assertEqual(order, ["commit", "invalidate"])
        bump_cache.assert_awaited_once_with(None)

    async def test_adjust_inventory_deducts_stock_successfully(self):
        sku = make_sku(stock=10)

        async def add_adjustment(record: InventoryAdjustmentModel) -> None:
            record.id = 6
            record.created_at = datetime.now(UTC)

        payload = InventoryAdjustmentCreate(quantity_delta=-4, reason="fulfilled")
        with (
            patch(
                "app.modules.inventory.service.InventoryRepository"
            ) as repository_cls,
            patch(
                "app.modules.inventory.service.bump_catalog_cache_version",
                new=AsyncMock(),
            ),
        ):
            repository = repository_cls.return_value
            repository.get_sku_for_update = AsyncMock(return_value=sku)
            repository.add_adjustment = AsyncMock(side_effect=add_adjustment)

            result = await service.adjust_inventory(
                self.db, None, sku.id, payload, adjusted_by_admin_id=8
            )

        self.assertEqual(sku.stock, 6)
        self.assertEqual(result.quantity_delta, -4)
        self.assertEqual(result.quantity_before, 10)
        self.assertEqual(result.quantity_after, 6)
        self.db.commit.assert_awaited()

    async def test_adjust_inventory_rejects_negative_result_without_commit(self):
        sku = make_sku(stock=2)
        with patch(
            "app.modules.inventory.service.InventoryRepository"
        ) as repository_cls:
            repository = repository_cls.return_value
            repository.get_sku_for_update = AsyncMock(return_value=sku)
            repository.add_adjustment = AsyncMock()

            with self.assertRaises(BadRequestError):
                await service.adjust_inventory(
                    self.db,
                    None,
                    sku.id,
                    InventoryAdjustmentCreate(quantity_delta=-3, reason="sale"),
                    adjusted_by_admin_id=8,
                )

        repository.add_adjustment.assert_not_awaited()
        self.db.commit.assert_not_awaited()

    async def test_adjust_inventory_rejects_stock_overflow(self):
        sku = make_sku(stock=2_147_483_647)
        with patch(
            "app.modules.inventory.service.InventoryRepository"
        ) as repository_cls:
            repository_cls.return_value.get_sku_for_update = AsyncMock(return_value=sku)

            with self.assertRaises(BadRequestError):
                await service.adjust_inventory(
                    self.db,
                    None,
                    sku.id,
                    InventoryAdjustmentCreate(quantity_delta=1, reason="restock"),
                    adjusted_by_admin_id=8,
                )

        self.db.commit.assert_not_awaited()

    async def test_adjust_inventory_returns_none_for_missing_sku(self):
        with patch(
            "app.modules.inventory.service.InventoryRepository"
        ) as repository_cls:
            repository_cls.return_value.get_sku_for_update = AsyncMock(
                return_value=None
            )

            result = await service.adjust_inventory(
                self.db,
                None,
                999,
                InventoryAdjustmentCreate(quantity_delta=1, reason="restock"),
                adjusted_by_admin_id=8,
            )

        self.assertIsNone(result)
        self.db.commit.assert_not_awaited()

    async def test_list_adjustments_returns_page(self):
        now = datetime.now(UTC)
        adjustment = InventoryAdjustmentModel(
            id=3,
            sku_id=1,
            quantity_delta=2,
            quantity_before=4,
            quantity_after=6,
            reason="restock",
            adjusted_by_id=8,
            created_at=now,
        )
        with patch(
            "app.modules.inventory.service.InventoryRepository"
        ) as repository_cls:
            repository = repository_cls.return_value
            repository.get_sku = AsyncMock(return_value=make_sku())
            repository.list_adjustments = AsyncMock(return_value=[adjustment])
            repository.count_adjustments = AsyncMock(return_value=1)

            result = await service.list_adjustments(
                self.db, 1, PageParams(limit=10, offset=0)
            )

        self.assertIsNotNone(result)
        self.assertEqual(result.total, 1)
        self.assertEqual(result.items[0].quantity_after, 6)


if __name__ == "__main__":
    unittest.main()
