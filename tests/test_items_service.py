import json
import logging
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.item import ItemCreate, ItemRead
from app.services import items


def make_item(item_id: int, name: str = "測試商品", description: str = "測試描述"):
    return SimpleNamespace(id=item_id, name=name, description=description)


class ItemServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = AsyncMock(spec=AsyncSession)
        self.redis = AsyncMock()

    async def test_list_items_returns_cached_items_without_querying_database(self):
        cached_items = [
            {"id": 1, "name": "測試商品", "description": "測試描述"},
        ]
        self.redis.get.side_effect = ["2", json.dumps(cached_items, ensure_ascii=False)]

        result = await items.list_items(self.db, self.redis)

        self.assertEqual([item.model_dump() for item in result], cached_items)
        self.db.execute.assert_not_awaited()
        self.redis.set.assert_not_awaited()

    async def test_list_items_queries_database_and_caches_result_on_miss(self):
        self.redis.get.side_effect = ["0", None]
        query_result = MagicMock()
        query_result.scalars.return_value.all.return_value = [make_item(1)]
        self.db.execute.return_value = query_result

        result = await items.list_items(self.db, self.redis)

        self.assertEqual([item.id for item in result], [1])
        self.db.execute.assert_awaited_once()
        self.redis.set.assert_awaited_once_with(
            "items:list:0",
            json.dumps([result[0].model_dump(mode="json")]),
            ex=items.CACHE_TTL_SECONDS,
        )

    async def test_list_items_falls_back_to_database_when_redis_is_unavailable(self):
        self.redis.get.side_effect = RedisError("Redis unavailable")
        query_result = MagicMock()
        query_result.scalars.return_value.all.return_value = [make_item(1)]
        self.db.execute.return_value = query_result

        with self.assertLogs(items.logger, level=logging.WARNING):
            result = await items.list_items(self.db, self.redis)

        self.assertEqual([item.id for item in result], [1])
        self.db.execute.assert_awaited_once()
        self.redis.set.assert_not_awaited()

    async def test_get_item_returns_cached_item_without_database_lookup(self):
        cached_item = ItemRead(id=7, name="測試商品", description="測試描述")
        self.redis.get.side_effect = ["3", cached_item.model_dump_json()]

        result = await items.get_item(self.db, self.redis, 7)

        self.assertEqual(result, cached_item)
        self.db.get.assert_not_awaited()
        self.redis.set.assert_not_awaited()

    async def test_get_item_queries_database_and_caches_result_on_miss(self):
        self.redis.get.side_effect = ["0", None]
        self.db.get.return_value = make_item(7)

        result = await items.get_item(self.db, self.redis, 7)

        self.assertEqual(result.id, 7)
        self.db.get.assert_awaited_once_with(items.ItemModel, 7)
        self.redis.set.assert_awaited_once_with(
            "items:7:0",
            result.model_dump_json(),
            ex=items.CACHE_TTL_SECONDS,
        )

    async def test_get_item_returns_none_when_item_does_not_exist(self):
        self.redis.get.side_effect = ["0", None]
        self.db.get.return_value = None

        result = await items.get_item(self.db, self.redis, 404)

        self.assertIsNone(result)
        self.redis.set.assert_not_awaited()

    async def test_create_item_commits_and_invalidates_list_cache(self):
        async def assign_id(instance):
            instance.id = 10

        self.db.refresh.side_effect = assign_id
        payload = ItemCreate(name="新增商品", description="新增描述")

        result = await items.create_item(self.db, self.redis, payload)

        self.assertEqual(
            result.model_dump(),
            {
                "id": 10,
                "name": "新增商品",
                "description": "新增描述",
            },
        )
        self.db.add.assert_called_once()
        self.db.commit.assert_awaited_once()
        self.db.refresh.assert_awaited_once()
        self.redis.incr.assert_awaited_once_with(items.LIST_VERSION_KEY)

    async def test_update_item_commits_and_invalidates_list_and_item_caches(self):
        self.db.get.return_value = make_item(7)
        payload = ItemCreate(name="更新商品", description="更新描述")

        result = await items.update_item(self.db, self.redis, 7, payload)

        self.assertEqual(result.name, "更新商品")
        self.assertEqual(result.description, "更新描述")
        self.db.commit.assert_awaited_once()
        self.redis.incr.assert_has_awaits(
            [
                unittest.mock.call(items.LIST_VERSION_KEY),
                unittest.mock.call(items.ITEM_VERSION_KEY.format(item_id=7)),
            ]
        )

    async def test_update_missing_item_does_not_commit_or_invalidate_caches(self):
        self.db.get.return_value = None

        result = await items.update_item(
            self.db,
            self.redis,
            404,
            ItemCreate(name="不存在"),
        )

        self.assertIsNone(result)
        self.db.commit.assert_not_awaited()
        self.redis.incr.assert_not_awaited()

    async def test_delete_item_commits_and_invalidates_list_and_item_caches(self):
        self.db.get.return_value = make_item(7)

        result = await items.delete_item(self.db, self.redis, 7)

        self.assertTrue(result)
        self.db.delete.assert_awaited_once()
        self.db.commit.assert_awaited_once()
        self.redis.incr.assert_has_awaits(
            [
                unittest.mock.call(items.LIST_VERSION_KEY),
                unittest.mock.call(items.ITEM_VERSION_KEY.format(item_id=7)),
            ]
        )

    async def test_delete_missing_item_does_not_commit_or_invalidate_caches(self):
        self.db.get.return_value = None

        result = await items.delete_item(self.db, self.redis, 404)

        self.assertFalse(result)
        self.db.delete.assert_not_awaited()
        self.db.commit.assert_not_awaited()
        self.redis.incr.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
