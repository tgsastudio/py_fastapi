from collections.abc import Sequence
from typing import Any, Generic, TypeVar

from sqlalchemy import func, inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """通用非同步 SQLAlchemy Repository；僅執行 flush 不自行 commit，交易由 UnitOfWork 統一控制。"""

    model: type[ModelT]

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, entity_id: Any) -> ModelT | None:
        return await self.session.get(self.model, entity_id)

    async def list(self, *, offset: int = 0, limit: int = 100) -> Sequence[ModelT]:
        stmt = select(self.model)
        # 預設依主鍵排序，確保 offset/limit 分頁順序穩定一致
        pk_cols = inspect(self.model).primary_key
        if pk_cols:
            stmt = stmt.order_by(*pk_cols)
        statement = stmt.offset(offset).limit(limit)
        result = await self.session.execute(statement)
        return result.scalars().all()

    async def count(self) -> int:
        statement = select(func.count()).select_from(self.model)
        result = await self.session.execute(statement)
        return int(result.scalar_one())

    async def add(self, entity: ModelT) -> ModelT:
        self.session.add(entity)
        await self.session.flush()
        return entity

    async def delete(self, entity: ModelT) -> None:
        await self.session.delete(entity)
        await self.session.flush()

    async def flush(self) -> None:
        await self.session.flush()
