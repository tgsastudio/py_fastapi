import unittest
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_admin_access_token, hash_password
from app.modules.admin import service
from app.modules.admin.models import AdminModel
from app.modules.admin.schemas import AdminLoginRequest


def make_admin(*, is_active: bool = True) -> AdminModel:
    admin = AdminModel()
    admin.id = 17
    admin.email = "admin@example.com"
    admin.hashed_password = hash_password("AdminPassword123!")
    admin.is_active = is_active
    admin.created_at = datetime.now(UTC)
    admin.updated_at = admin.created_at
    return admin


class AdminServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = AsyncMock(spec=AsyncSession)

    async def test_admin_login_issues_separate_token_type_and_scopes(self):
        admin = make_admin()
        with patch("app.modules.admin.service.AdminRepository") as repository_cls:
            repository_cls.return_value.get_by_email = AsyncMock(return_value=admin)

            result = await service.authenticate_admin(
                self.db,
                AdminLoginRequest(
                    email="ADMIN@example.com", password="AdminPassword123!"
                ),
            )

        claims = decode_admin_access_token(result.access_token)
        self.assertEqual(claims["sub"], str(admin.id))
        self.assertEqual(claims["scopes"], service.ADMIN_SCOPES)
        self.assertEqual(
            result.expires_in, service.settings.access_token_expire_minutes * 60
        )

    async def test_admin_login_rejects_unknown_account(self):
        with patch("app.modules.admin.service.AdminRepository") as repository_cls:
            repository_cls.return_value.get_by_email = AsyncMock(return_value=None)

            with self.assertRaises(UnauthorizedError):
                await service.authenticate_admin(
                    self.db,
                    AdminLoginRequest(
                        email="missing@example.com", password="somepassword"
                    ),
                )

    async def test_admin_login_rejects_inactive_account(self):
        with patch("app.modules.admin.service.AdminRepository") as repository_cls:
            repository_cls.return_value.get_by_email = AsyncMock(
                return_value=make_admin(is_active=False)
            )

            with self.assertRaises(ForbiddenError):
                await service.authenticate_admin(
                    self.db,
                    AdminLoginRequest(
                        email="admin@example.com", password="AdminPassword123!"
                    ),
                )

    async def test_admin_login_rejects_wrong_password(self):
        with patch("app.modules.admin.service.AdminRepository") as repository_cls:
            repository_cls.return_value.get_by_email = AsyncMock(
                return_value=make_admin()
            )

            with self.assertRaises(UnauthorizedError):
                await service.authenticate_admin(
                    self.db,
                    AdminLoginRequest(
                        email="admin@example.com", password="WrongPassword123!"
                    ),
                )


if __name__ == "__main__":
    unittest.main()
