import unittest
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, UnauthorizedError
from app.core.security import hash_password, verify_password
from app.modules.users import service
from app.modules.users.models import UserModel
from app.modules.users.schemas import UserCreate


def make_user(
    *,
    user_id: int = 1,
    email: str = "user@example.com",
    password: str = "StrongPass123!",
    role: str = "user",
    is_active: bool = True,
) -> UserModel:
    user = UserModel()
    user.id = user_id
    user.email = email
    user.hashed_password = hash_password(password)
    user.role = role
    user.is_active = is_active
    user.created_at = datetime.now(UTC)
    user.updated_at = user.created_at
    return user


class UsersServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = AsyncMock(spec=AsyncSession)

    async def test_register_normalizes_email_and_hashes_password(self):
        async def assign_defaults(user: UserModel) -> None:
            user.id = 1
            user.created_at = datetime.now(UTC)
            user.updated_at = user.created_at

        self.db.refresh.side_effect = assign_defaults
        with patch("app.modules.users.service.UserRepository") as repository_cls:
            repository = repository_cls.return_value
            repository.get_by_email = AsyncMock(return_value=None)
            repository.add = AsyncMock()

            result = await service.register_user(
                self.db,
                UserCreate(
                    email="User@Example.COM",
                    password="StrongPass123!",
                ),
            )

        repository.get_by_email.assert_awaited_once_with("user@example.com")
        created_user = repository.add.await_args.args[0]
        self.assertEqual(created_user.email, "user@example.com")
        self.assertEqual(created_user.role, service.DEFAULT_ROLE)
        self.assertTrue(created_user.is_active)
        self.assertNotEqual(created_user.hashed_password, "StrongPass123!")
        self.assertTrue(verify_password("StrongPass123!", created_user.hashed_password))
        self.assertEqual(result.email, "user@example.com")
        self.assertNotIn("hashed_password", result.model_dump())
        self.db.commit.assert_awaited_once()

    async def test_register_duplicate_email_raises_conflict(self):
        with patch("app.modules.users.service.UserRepository") as repository_cls:
            repository = repository_cls.return_value
            repository.get_by_email = AsyncMock(return_value=make_user())
            repository.add = AsyncMock()

            with self.assertRaises(ConflictError):
                await service.register_user(
                    self.db,
                    UserCreate(
                        email="user@example.com",
                        password="StrongPass123!",
                    ),
                )

        repository.add.assert_not_awaited()
        self.db.commit.assert_not_awaited()

    async def test_get_profile_rejects_malformed_subject(self):
        with self.assertRaises(UnauthorizedError):
            await service.get_profile(self.db, "not-a-number")

    async def test_get_profile_rejects_missing_user(self):
        with patch("app.modules.users.service.UserRepository") as repository_cls:
            repository_cls.return_value.get = AsyncMock(return_value=None)

            with self.assertRaises(UnauthorizedError):
                await service.get_profile(self.db, "1")

    async def test_get_profile_rejects_inactive_user(self):
        with patch("app.modules.users.service.UserRepository") as repository_cls:
            repository_cls.return_value.get = AsyncMock(
                return_value=make_user(is_active=False)
            )

            with self.assertRaises(ForbiddenError):
                await service.get_profile(self.db, "1")

    async def test_get_profile_returns_user(self):
        user = make_user()
        with patch("app.modules.users.service.UserRepository") as repository_cls:
            repository_cls.return_value.get = AsyncMock(return_value=user)

            result = await service.get_profile(self.db, str(user.id))

        self.assertEqual(result.id, user.id)
        self.assertEqual(result.email, user.email)
        self.assertNotIn("hashed_password", result.model_dump())


if __name__ == "__main__":
    unittest.main()
