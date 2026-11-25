from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, UnauthorizedError
from app.core.security import hash_password
from app.db.uow import UnitOfWork
from app.modules.users.models import UserModel
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import UserCreate, UserRead

DEFAULT_ROLE = "user"


def normalize_email(email: str) -> str:
    """統一去除前後空白並轉小寫，避免同信箱因大小寫差異重複註冊或登入失敗。"""
    return email.strip().lower()


async def register_user(db: AsyncSession, payload: UserCreate) -> UserRead:
    """建立新會員帳號並以 Argon2 雜湊密碼，回傳的 UserRead 絕不包含 hashed_password。"""
    email = normalize_email(payload.email)
    repository = UserRepository(db)
    if await repository.get_by_email(email) is not None:
        raise ConflictError("Email is already registered")

    user = UserModel()
    user.email = email
    user.hashed_password = hash_password(payload.password)
    user.role = DEFAULT_ROLE
    user.is_active = True

    async with UnitOfWork(db):
        await repository.add(user)
    await db.refresh(user)
    return UserRead.model_validate(user)


async def get_profile(db: AsyncSession, subject: str) -> UserRead:
    try:
        user_id = int(subject)
    except ValueError as exc:
        raise UnauthorizedError("Invalid token subject") from exc

    user = await UserRepository(db).get(user_id)
    if user is None:
        raise UnauthorizedError("User no longer exists")
    if not user.is_active:
        raise ForbiddenError("Account is inactive")
    return UserRead.model_validate(user)
