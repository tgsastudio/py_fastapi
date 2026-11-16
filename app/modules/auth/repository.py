from datetime import datetime

from sqlalchemy import select, update

from app.db.repository import BaseRepository
from app.modules.auth.models import RefreshTokenModel


class RefreshTokenRepository(BaseRepository[RefreshTokenModel]):
    model = RefreshTokenModel

    async def get_by_hash(
        self, token_hash: str, *, for_update: bool = False
    ) -> RefreshTokenModel | None:
        statement = select(RefreshTokenModel).where(
            RefreshTokenModel.token_hash == token_hash
        )
        if for_update:
            statement = statement.with_for_update()
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def revoke_all_for_user(self, user_id: int, *, revoked_at: datetime) -> None:
        statement = (
            update(RefreshTokenModel)
            .where(
                RefreshTokenModel.user_id == user_id,
                RefreshTokenModel.revoked_at.is_(None),
                RefreshTokenModel.expires_at > revoked_at,
            )
            .values(revoked_at=revoked_at)
            .execution_options(synchronize_session=False)
        )
        await self.session.execute(statement)
