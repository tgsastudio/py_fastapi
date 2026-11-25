import asyncio
from getpass import getpass

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.security import hash_password
from app.db.session import engine
from app.db.uow import UnitOfWork
from app.modules.admin.models import AdminModel
from app.modules.admin.repository import AdminRepository


async def create_admin(email: str, password: str) -> None:
    """供維運 CLI 建立初始後台管理員帳號（後台不開放公開註冊端點）。"""
    normalized_email = email.strip().lower()
    async with async_sessionmaker(engine, expire_on_commit=False)() as db:
        repository = AdminRepository(db)
        if await repository.get_by_email(normalized_email) is not None:
            raise ValueError("An administrator with this email already exists")
        admin = AdminModel(
            email=normalized_email,
            hashed_password=hash_password(password),
            is_active=True,
        )
        async with UnitOfWork(db):
            await repository.add(admin)


def main() -> None:
    email = input("Administrator email: ").strip()
    password = getpass("Administrator password: ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match")
    if len(password) < 12:
        raise SystemExit("Administrator passwords must be at least 12 characters")
    asyncio.run(create_admin(email, password))
    print("Administrator account created")


if __name__ == "__main__":
    main()
