from sqlalchemy import select

from app.db.repository import BaseRepository
from app.modules.admin.models import AdminModel


class AdminRepository(BaseRepository[AdminModel]):
    model = AdminModel

    async def get_by_email(self, email: str) -> AdminModel | None:
        statement = select(AdminModel).where(AdminModel.email == email)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()
