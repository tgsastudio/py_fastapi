import unittest
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.core.pagination import PageParams
from app.modules.catalog import service as catalog_service
from app.modules.catalog.models import (
    AttributeModel,
    AttributeValueModel,
    CategoryModel,
    ProductModel,
    SkuAttributeValueModel,
    SkuModel,
)
from app.modules.catalog.repository import CategoryRepository
from app.modules.catalog.schemas import (
    AttributeValueCreate,
    CategoryCreate,
    CategoryUpdate,
    ProductCreate,
    ProductUpdate,
    SkuCreate,
    SkuUpdate,
)


def now():
    return datetime.now(UTC)


def make_category(
    cat_id: int = 1,
    name: str = "服飾",
    parent_id: int | None = None,
    is_active: bool = True,
) -> CategoryModel:
    return CategoryModel(
        id=cat_id,
        name=name,
        parent_id=parent_id,
        is_active=is_active,
        created_at=now(),
        updated_at=now(),
    )


def make_attribute_value(
    value_id: int = 1,
    attribute_id: int = 10,
    value: str = "紅",
    is_active: bool = True,
) -> AttributeValueModel:
    return AttributeValueModel(
        id=value_id,
        attribute_id=attribute_id,
        value=value,
        is_active=is_active,
        created_at=now(),
        updated_at=now(),
    )


def make_sku_attribute_value(
    sku_id: int = 1,
    av: AttributeValueModel | None = None,
) -> SkuAttributeValueModel:
    av = av or make_attribute_value()
    sav = SkuAttributeValueModel(
        sku_id=sku_id,
        attribute_value_id=av.id,
    )
    sav.attribute_value = av
    return sav


def make_product(
    product_id: int = 1,
    name: str = "經典T恤",
    category_id: int | None = None,
    skus: list[SkuModel] | None = None,
) -> ProductModel:
    return ProductModel(
        id=product_id,
        name=name,
        description="demo",
        brand="DemoBrand",
        category_id=category_id,
        is_active=True,
        created_at=now(),
        updated_at=now(),
        skus=skus or [],
    )


def make_sku(
    sku_id: int = 1,
    product_id: int = 1,
    sku_code: str = "SKU-001",
    price: Decimal = Decimal("399"),
    stock: int = 100,
    attribute_values: list[AttributeValueModel] | None = None,
) -> SkuModel:
    sku = SkuModel(
        id=sku_id,
        product_id=product_id,
        sku_code=sku_code,
        barcode="BC-001",
        price=price,
        compare_at_price=None,
        stock=stock,
        is_active=True,
        created_at=now(),
        updated_at=now(),
    )
    if attribute_values is not None:
        sku.sku_attribute_values = [
            make_sku_attribute_value(sku_id=sku_id, av=av) for av in attribute_values
        ]
    else:
        sku.sku_attribute_values = []
    return sku


def make_sync_execute_result(rows):
    scalars = MagicMock()
    scalars.all.return_value = rows
    sync_result = MagicMock()
    sync_result.scalars.return_value = scalars
    return sync_result


class CatalogCategoryServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = AsyncMock(spec=AsyncSession)

    async def test_list_categories_builds_tree(self):
        parent = make_category(1, "服飾")
        child = make_category(2, "上衣", parent_id=1)
        with patch("app.modules.catalog.service.CategoryRepository") as repo_cls:
            repo_cls.return_value.list_active = AsyncMock(return_value=[parent, child])
            tree = await catalog_service.list_categories(self.db)

        self.assertEqual(len(tree), 1)
        self.assertEqual(tree[0].name, "服飾")
        self.assertEqual(len(tree[0].children), 1)
        self.assertEqual(tree[0].children[0].name, "上衣")

    async def test_category_repository_list_active_filters_inactive(self):
        active = make_category(1, "服飾", is_active=True)
        execute = AsyncMock(return_value=make_sync_execute_result([active]))
        self.db.execute = execute

        rows = await CategoryRepository(self.db).list_active()

        # 確認查詢條件包含 is_active 過濾
        stmt = execute.call_args.args[0]
        self.assertIsNotNone(stmt.whereclause)
        self.assertIn("is_active", str(stmt.whereclause))
        self.assertEqual([r.name for r in rows], ["服飾"])

    async def test_list_attributes_uses_repository(self):
        attr = AttributeModel(
            id=1,
            name="color",
            label="顏色",
            is_active=True,
            created_at=now(),
            updated_at=now(),
        )
        with patch("app.modules.catalog.service.AttributeRepository") as repo_cls:
            repo_cls.return_value.list_active = AsyncMock(return_value=[attr])
            result = await catalog_service.list_attributes(self.db)

        self.assertEqual([a.label for a in result], ["顏色"])

    async def test_create_category_rejects_missing_parent(self):
        with patch("app.modules.catalog.service.CategoryRepository") as repo_cls:
            repo_cls.return_value.get = AsyncMock(return_value=None)
            with self.assertRaises(BadRequestError):
                await catalog_service.create_category(
                    self.db, CategoryCreate(name="上衣", parent_id=999)
                )

    async def test_update_category_returns_none_when_missing(self):
        with patch("app.modules.catalog.service.CategoryRepository") as repo_cls:
            repo_cls.return_value.get = AsyncMock(return_value=None)
            result = await catalog_service.update_category(
                self.db, 999, CategoryUpdate(name="新名稱")
            )
        self.assertIsNone(result)

    async def test_update_category_rejects_self_parent(self):
        with patch("app.modules.catalog.service.CategoryRepository") as repo_cls:
            repo_cls.return_value.get = AsyncMock(return_value=make_category())
            with self.assertRaises(BadRequestError):
                await catalog_service.update_category(
                    self.db, 1, CategoryUpdate(parent_id=1)
                )

    async def test_update_category_rejects_indirect_cycle(self):
        # category 1 要移到 category 2 底下，但 category 2 的父節點是 1
        with patch("app.modules.catalog.service.CategoryRepository") as repo_cls:
            repo = repo_cls.return_value
            repo.get = AsyncMock(
                side_effect=[
                    make_category(1, "服飾"),  # get(category_id=1)
                    make_category(2, "上衣", parent_id=1),  # get(new_parent_id=2)
                ]
            )
            with self.assertRaises(BadRequestError):
                await catalog_service.update_category(
                    self.db, 1, CategoryUpdate(parent_id=2)
                )

    async def test_delete_category_returns_false_when_missing(self):
        with patch("app.modules.catalog.service.CategoryRepository") as repo_cls:
            repo_cls.return_value.get = AsyncMock(return_value=None)
            result = await catalog_service.delete_category(self.db, 999)
        self.assertFalse(result)


class CatalogAttributeServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = AsyncMock(spec=AsyncSession)

    async def test_create_attribute_value_requires_attribute(self):
        with patch("app.modules.catalog.service.AttributeRepository") as repo_cls:
            repo_cls.return_value.get = AsyncMock(return_value=None)
            with self.assertRaises(NotFoundError):
                await catalog_service.create_attribute_value(
                    self.db, 999, AttributeValueCreate(value="紅")
                )

    async def test_list_attribute_values_requires_attribute(self):
        with patch("app.modules.catalog.service.AttributeRepository") as repo_cls:
            repo_cls.return_value.get_active_with_values = AsyncMock(return_value=None)
            with self.assertRaises(NotFoundError):
                await catalog_service.list_attribute_values(self.db, 999)

    async def test_list_attribute_values_filters_inactive_values(self):
        attr = AttributeModel(
            id=10,
            name="color",
            label="顏色",
            is_active=True,
            created_at=now(),
            updated_at=now(),
            values=[
                make_attribute_value(1, 10, "紅", is_active=True),
                make_attribute_value(2, 10, "隱藏色", is_active=False),
            ],
        )
        with patch("app.modules.catalog.service.AttributeRepository") as repo_cls:
            repo_cls.return_value.get_active_with_values = AsyncMock(return_value=attr)
            result = await catalog_service.list_attribute_values(self.db, 10)

        self.assertEqual([v.value for v in result], ["紅"])


class CatalogProductServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = AsyncMock(spec=AsyncSession)

    async def test_create_product_rejects_missing_category(self):
        with (
            patch("app.modules.catalog.service.ProductRepository") as prod_repo,
            patch("app.modules.catalog.service.CategoryRepository") as cat_repo,
        ):
            cat_repo.return_value.get = AsyncMock(return_value=None)
            with self.assertRaises(BadRequestError):
                await catalog_service.create_product(
                    self.db, ProductCreate(name="T恤", category_id=999)
                )
        prod_repo.return_value.add.assert_not_called()

    async def test_get_product_returns_none_when_missing(self):
        with patch("app.modules.catalog.service.ProductRepository") as repo_cls:
            repo_cls.return_value.get_active_detail = AsyncMock(return_value=None)
            result = await catalog_service.get_product(self.db, 999)
        self.assertIsNone(result)

    async def test_get_product_returns_detail_with_skus(self):
        values = [
            make_attribute_value(1, 10, "紅", is_active=True),
            make_attribute_value(2, 11, "M", is_active=True),
            make_attribute_value(3, 12, "停用材質", is_active=False),
        ]
        sku = make_sku(sku_id=1, product_id=5, attribute_values=values)
        inactive_sku = make_sku(sku_id=2, product_id=5, sku_code="SKU-INACTIVE")
        inactive_sku.is_active = False
        product = make_product(product_id=5, name="經典T恤", skus=[sku, inactive_sku])
        with patch("app.modules.catalog.service.ProductRepository") as repo_cls:
            repo_cls.return_value.get_active_detail = AsyncMock(return_value=product)
            result = await catalog_service.get_product(self.db, 5)

        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(len(result.skus), 1)
        self.assertEqual(result.skus[0].sku_code, "SKU-001")
        self.assertEqual(
            {v.value for v in result.skus[0].attribute_values}, {"紅", "M"}
        )

    async def test_update_product_returns_none_when_missing(self):
        with patch("app.modules.catalog.service.ProductRepository") as repo_cls:
            repo_cls.return_value.get = AsyncMock(return_value=None)
            result = await catalog_service.update_product(
                self.db, 999, ProductUpdate(name="新名稱")
            )
        self.assertIsNone(result)

    async def test_update_product_rejects_missing_category(self):
        with (
            patch("app.modules.catalog.service.ProductRepository") as prod_repo,
            patch("app.modules.catalog.service.CategoryRepository") as cat_repo,
        ):
            prod_repo.return_value.get = AsyncMock(return_value=make_product())
            cat_repo.return_value.get = AsyncMock(return_value=None)
            with self.assertRaises(BadRequestError):
                await catalog_service.update_product(
                    self.db, 1, ProductUpdate(category_id=999)
                )

    async def test_list_products_returns_page(self):
        rows = [make_product(1), make_product(2)]
        with patch("app.modules.catalog.service.ProductRepository") as repo_cls:
            repo_cls.return_value.list_active = AsyncMock(return_value=rows)
            repo_cls.return_value.count_active = AsyncMock(return_value=2)
            page = PageParams(limit=10, offset=0)
            result = await catalog_service.list_products(self.db, page)
        self.assertEqual(result.total, 2)
        self.assertEqual(len(result.items), 2)


class CatalogSkuServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = AsyncMock(spec=AsyncSession)

    async def test_create_sku_rejects_missing_product(self):
        with patch("app.modules.catalog.service.ProductRepository") as repo_cls:
            repo_cls.return_value.get = AsyncMock(return_value=None)
            with self.assertRaises(NotFoundError):
                await catalog_service.create_sku(
                    self.db, 999, SkuCreate(sku_code="X", price=Decimal("10"))
                )

    def test_sku_create_does_not_allow_direct_stock_assignment(self):
        with self.assertRaises(ValidationError):
            SkuCreate(sku_code="X", price=Decimal("10"), stock=5)

    def test_sku_update_does_not_allow_direct_stock_assignment(self):
        with self.assertRaises(ValidationError):
            SkuUpdate(stock=5)

    async def test_create_sku_rejects_unknown_attribute_value(self):
        with (
            patch("app.modules.catalog.service.ProductRepository") as prod_repo,
            patch("app.modules.catalog.service.AttributeValueRepository") as val_repo,
        ):
            prod_repo.return_value.get = AsyncMock(return_value=make_product())
            val_repo.return_value.list_by_ids = AsyncMock(return_value=[])
            with self.assertRaises(BadRequestError):
                await catalog_service.create_sku(
                    self.db,
                    1,
                    SkuCreate(
                        sku_code="X", price=Decimal("10"), attribute_value_ids=[1]
                    ),
                )

    async def test_create_sku_rejects_duplicate_attribute(self):
        # 同一個 attribute（顏色）的多個值：紅色 + 藍色
        red = make_attribute_value(1, 10, "紅")
        blue = make_attribute_value(2, 10, "藍")
        with (
            patch("app.modules.catalog.service.ProductRepository") as prod_repo,
            patch("app.modules.catalog.service.AttributeValueRepository") as val_repo,
        ):
            prod_repo.return_value.get = AsyncMock(return_value=make_product())
            val_repo.return_value.list_by_ids = AsyncMock(return_value=[red, blue])
            with self.assertRaises(BadRequestError):
                await catalog_service.create_sku(
                    self.db,
                    1,
                    SkuCreate(
                        sku_code="X",
                        price=Decimal("10"),
                        attribute_value_ids=[1, 2],
                    ),
                )

    async def test_create_sku_success(self):
        red = make_attribute_value(1, 10, "紅")
        m = make_attribute_value(2, 11, "M")
        created_sku = make_sku(1, 5, "SKU-NEW", attribute_values=[red, m])
        with (
            patch("app.modules.catalog.service.ProductRepository") as prod_repo,
            patch("app.modules.catalog.service.AttributeValueRepository") as val_repo,
            patch("app.modules.catalog.service.SkuRepository") as sku_repo,
        ):
            prod_repo.return_value.get = AsyncMock(return_value=make_product(5))
            val_repo.return_value.list_by_ids = AsyncMock(return_value=[red, m])
            repo = sku_repo.return_value
            repo.add = AsyncMock(return_value=None)
            repo.get_detail = AsyncMock(return_value=created_sku)

            result = await catalog_service.create_sku(
                self.db,
                5,
                SkuCreate(
                    sku_code="SKU-NEW",
                    price=Decimal("399"),
                    attribute_value_ids=[1, 2],
                ),
            )

        self.assertEqual(result.sku_code, "SKU-NEW")
        self.assertEqual({v.value for v in result.attribute_values}, {"紅", "M"})
        sku_repo.return_value.add.assert_awaited_once()

    async def test_get_sku_returns_none_when_missing(self):
        with patch("app.modules.catalog.service.SkuRepository") as repo_cls:
            repo_cls.return_value.get_active_detail = AsyncMock(return_value=None)
            result = await catalog_service.get_sku(self.db, 999)
        self.assertIsNone(result)

    async def test_update_sku_returns_none_when_missing(self):
        with patch("app.modules.catalog.service.SkuRepository") as repo_cls:
            repo_cls.return_value.get_detail = AsyncMock(return_value=None)
            result = await catalog_service.update_sku(
                self.db, 999, SkuUpdate(price=Decimal("10"))
            )
        self.assertIsNone(result)

    async def test_update_sku_replaces_attribute_values(self):
        old_red = make_attribute_value(1, 10, "紅")
        new_blue = make_attribute_value(3, 10, "藍")
        original = make_sku(1, 5, "SKU-001", attribute_values=[old_red])
        refreshed = make_sku(1, 5, "SKU-001", attribute_values=[new_blue])
        with (
            patch("app.modules.catalog.service.SkuRepository") as repo_cls,
            patch("app.modules.catalog.service.AttributeValueRepository") as val_repo,
        ):
            repo = repo_cls.return_value
            repo.get_detail = AsyncMock(side_effect=[original, refreshed])
            repo.flush = AsyncMock(return_value=None)
            val_repo.return_value.list_by_ids = AsyncMock(return_value=[new_blue])

            result = await catalog_service.update_sku(
                self.db, 1, SkuUpdate(attribute_value_ids=[3])
            )

        # 舊的 sav 應透過 relationship clear() 被清空（delete-orphan 由 ORM 標記刪除）
        self.assertEqual(original.sku_attribute_values, [])
        # original sav 應被刪除並由新規格取代
        self.assertEqual([v.value for v in result.attribute_values], ["藍"])

    async def test_delete_sku_returns_false_when_missing(self):
        with patch("app.modules.catalog.service.SkuRepository") as repo_cls:
            repo_cls.return_value.get_detail = AsyncMock(return_value=None)
            result = await catalog_service.delete_sku(self.db, 999)
        self.assertFalse(result)


def make_redis(store: dict[str, str] | None = None) -> tuple[MagicMock, dict[str, str]]:
    data: dict[str, str] = {} if store is None else store

    async def get(key: str) -> str | None:
        return data.get(key)

    async def setex(key: str, ttl: int, value: str) -> None:
        data[key] = value

    async def incr(key: str) -> int:
        data[key] = str(int(data.get(key, "0")) + 1)
        return int(data[key])

    redis = MagicMock(spec=Redis)
    redis.get = AsyncMock(side_effect=get)
    redis.setex = AsyncMock(side_effect=setex)
    redis.incr = AsyncMock(side_effect=incr)
    return redis, data


class CatalogCacheTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = AsyncMock(spec=AsyncSession)

    async def test_list_categories_served_from_cache_on_second_call(self):
        redis, store = make_redis()
        with patch("app.modules.catalog.service.CategoryRepository") as repo_cls:
            repo_cls.return_value.list_active = AsyncMock(
                return_value=[make_category(1, "服飾")]
            )

            first = await catalog_service.list_categories(self.db, redis)
            second = await catalog_service.list_categories(self.db, redis)

        repo_cls.return_value.list_active.assert_awaited_once()
        self.assertIn("catalog:categories:0", store)
        self.assertEqual([n.name for n in first], ["服飾"])
        self.assertEqual([n.name for n in second], ["服飾"])

    async def test_version_bump_invalidates_cached_value(self):
        redis, store = make_redis()
        with patch("app.modules.catalog.service.CategoryRepository") as repo_cls:
            repo_cls.return_value.list_active = AsyncMock(
                return_value=[make_category(1, "服飾")]
            )

            await catalog_service.list_categories(self.db, redis)
            store[catalog_service.CATALOG_VERSION_KEY] = "1"
            await catalog_service.list_categories(self.db, redis)

        self.assertEqual(repo_cls.return_value.list_active.await_count, 2)
        self.assertIn("catalog:categories:1", store)

    async def test_redis_failure_falls_back_to_db(self):
        redis, _ = make_redis()
        redis.get = AsyncMock(side_effect=RedisError("down"))
        with patch("app.modules.catalog.service.CategoryRepository") as repo_cls:
            repo_cls.return_value.list_active = AsyncMock(
                return_value=[make_category(1, "服飾")]
            )

            result = await catalog_service.list_categories(self.db, redis)

        self.assertEqual([n.name for n in result], ["服飾"])
        redis.setex.assert_not_awaited()

    async def test_missing_product_is_not_cached(self):
        redis, store = make_redis()
        with patch("app.modules.catalog.service.ProductRepository") as repo_cls:
            repo_cls.return_value.get_active_detail = AsyncMock(return_value=None)

            result = await catalog_service.get_product(self.db, 999, redis)

        self.assertIsNone(result)
        redis.setex.assert_not_awaited()
        self.assertEqual(store, {})

    async def test_write_bumps_version_after_commit(self):
        redis, store = make_redis()

        async def assign_defaults(model: CategoryModel) -> None:
            model.id = 1
            model.is_active = True
            model.created_at = now()
            model.updated_at = now()

        self.db.refresh.side_effect = assign_defaults
        order: list[str] = []
        self.db.commit.side_effect = lambda: order.append("commit")
        redis.incr.side_effect = lambda key: order.append("incr")
        with patch("app.modules.catalog.service.CategoryRepository") as repo_cls:
            repo_cls.return_value.add = AsyncMock()

            await catalog_service.create_category(
                self.db, CategoryCreate(name="服飾"), redis
            )

        self.assertEqual(order, ["commit", "incr"])

    async def test_write_without_redis_skips_cache(self):
        async def assign_defaults(model: CategoryModel) -> None:
            model.id = 1
            model.is_active = True
            model.created_at = now()
            model.updated_at = now()

        self.db.refresh.side_effect = assign_defaults
        with patch("app.modules.catalog.service.CategoryRepository") as repo_cls:
            repo_cls.return_value.add = AsyncMock()

            result = await catalog_service.create_category(
                self.db, CategoryCreate(name="服飾")
            )

        self.assertEqual(result.name, "服飾")


if __name__ == "__main__":
    unittest.main()
