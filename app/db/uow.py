from types import TracebackType

from sqlalchemy.ext.asyncio import AsyncSession


class UnitOfWork:
    """交易邊界管理器：包裹多個 Repository 操作，正常離開時 commit、發生例外時自動 rollback。"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def __aenter__(self) -> "UnitOfWork":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if exc_type is None:
            try:
                await self.session.commit()
            except BaseException:
                await self.session.rollback()
                raise
        else:
            await self.session.rollback()
