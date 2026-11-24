import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import (
    decode_access_token,
    hash_password,
    hash_refresh_token,
)
from app.modules.auth import service
from app.modules.auth.models import RefreshTokenModel
from app.modules.auth.schemas import LoginRequest
from app.modules.users.models import UserModel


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


def make_refresh_record(
    *,
    token: str = "old-refresh-token",
    user_id: int = 1,
    expires_at: datetime | None = None,
    revoked_at: datetime | None = None,
) -> RefreshTokenModel:
    record = RefreshTokenModel()
    record.id = 1
    record.user_id = user_id
    record.token_hash = hash_refresh_token(token)
    record.expires_at = expires_at or (datetime.now(UTC) + timedelta(days=1))
    record.revoked_at = revoked_at
    return record


class AuthServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = AsyncMock(spec=AsyncSession)

    async def test_authenticate_unknown_email_raises_unauthorized(self):
        with patch("app.modules.auth.service.UserRepository") as repository_cls:
            repository_cls.return_value.get_by_email = AsyncMock(return_value=None)

            with self.assertRaises(UnauthorizedError):
                await service.authenticate_user(
                    self.db,
                    LoginRequest(
                        email="missing@example.com",
                        password="StrongPass123!",
                    ),
                )

    async def test_authenticate_wrong_password_raises_unauthorized(self):
        with patch("app.modules.auth.service.UserRepository") as repository_cls:
            repository_cls.return_value.get_by_email = AsyncMock(
                return_value=make_user()
            )

            with self.assertRaises(UnauthorizedError):
                await service.authenticate_user(
                    self.db,
                    LoginRequest(
                        email="user@example.com",
                        password="WrongPass123!",
                    ),
                )

    async def test_authenticate_inactive_user_raises_forbidden(self):
        with patch("app.modules.auth.service.UserRepository") as repository_cls:
            repository_cls.return_value.get_by_email = AsyncMock(
                return_value=make_user(is_active=False)
            )

            with self.assertRaises(ForbiddenError):
                await service.authenticate_user(
                    self.db,
                    LoginRequest(
                        email="user@example.com",
                        password="StrongPass123!",
                    ),
                )

    async def test_authenticate_returns_user_for_valid_credentials(self):
        user = make_user()
        with patch("app.modules.auth.service.UserRepository") as repository_cls:
            repository_cls.return_value.get_by_email = AsyncMock(return_value=user)

            result = await service.authenticate_user(
                self.db,
                LoginRequest(
                    email="USER@example.com",
                    password="StrongPass123!",
                ),
            )

        self.assertIs(result, user)

    async def test_issue_tokens_persists_only_refresh_hash(self):
        user = make_user()
        with patch("app.modules.auth.service.RefreshTokenRepository") as repository_cls:
            repository = repository_cls.return_value
            repository.add = AsyncMock()

            result = await service.issue_tokens(self.db, user)

        record = repository.add.await_args.args[0]
        self.assertEqual(record.user_id, user.id)
        self.assertEqual(record.token_hash, hash_refresh_token(result.refresh_token))
        self.assertNotEqual(record.token_hash, result.refresh_token)
        self.assertEqual(result.token_type, "bearer")
        self.assertEqual(
            result.expires_in, service.settings.access_token_expire_minutes * 60
        )
        self.assertEqual(
            result.refresh_expires_in,
            service.settings.refresh_token_expire_days * 24 * 60 * 60,
        )
        payload = decode_access_token(result.access_token)
        self.assertEqual(payload["sub"], str(user.id))
        self.assertEqual(
            payload["scopes"],
            ["items:read"],
        )
        self.db.commit.assert_awaited_once()

    async def test_refresh_rotates_token(self):
        old_token = "old-refresh-token"
        record = make_refresh_record(token=old_token)
        user = make_user()

        with (
            patch("app.modules.auth.service.UserRepository") as user_repository_cls,
            patch(
                "app.modules.auth.service.RefreshTokenRepository"
            ) as token_repository_cls,
        ):
            user_repository_cls.return_value.get = AsyncMock(return_value=user)
            token_repository = token_repository_cls.return_value
            token_repository.get_by_hash = AsyncMock(return_value=record)
            token_repository.add = AsyncMock()
            token_repository.flush = AsyncMock()

            result = await service.refresh_tokens(self.db, old_token)

        self.assertIsNotNone(record.revoked_at)
        new_record = token_repository.add.await_args.args[0]
        self.assertEqual(
            new_record.token_hash, hash_refresh_token(result.refresh_token)
        )
        self.assertNotEqual(result.refresh_token, old_token)
        self.db.commit.assert_awaited_once()

    async def test_refresh_rejects_unknown_token(self):
        with patch(
            "app.modules.auth.service.RefreshTokenRepository"
        ) as token_repository_cls:
            token_repository_cls.return_value.get_by_hash = AsyncMock(return_value=None)

            with self.assertRaises(UnauthorizedError):
                await service.refresh_tokens(self.db, "unknown-token")

    async def test_refresh_rejects_expired_token(self):
        record = make_refresh_record(
            expires_at=datetime.now(UTC) - timedelta(seconds=1)
        )
        with patch(
            "app.modules.auth.service.RefreshTokenRepository"
        ) as token_repository_cls:
            token_repository = token_repository_cls.return_value
            token_repository.get_by_hash = AsyncMock(return_value=record)
            token_repository.revoke_all_for_user = AsyncMock()

            with self.assertRaises(UnauthorizedError):
                await service.refresh_tokens(self.db, "old-refresh-token")

        token_repository.revoke_all_for_user.assert_not_awaited()
        self.db.commit.assert_not_awaited()

    async def test_refresh_replay_revokes_all_sessions(self):
        record = make_refresh_record(
            revoked_at=datetime.now(UTC) - timedelta(seconds=1)
        )
        with patch(
            "app.modules.auth.service.RefreshTokenRepository"
        ) as token_repository_cls:
            token_repository = token_repository_cls.return_value
            token_repository.get_by_hash = AsyncMock(return_value=record)
            token_repository.revoke_all_for_user = AsyncMock()

            with self.assertRaises(UnauthorizedError):
                await service.refresh_tokens(self.db, "old-refresh-token")

        token_repository.revoke_all_for_user.assert_awaited_once()
        self.db.commit.assert_awaited_once()

    async def test_refresh_replay_cache_hit_revokes_all_sessions(self):
        old_token = "old-refresh-token"
        record = make_refresh_record(token=old_token)
        redis = object()

        with (
            patch(
                "app.modules.auth.service.cache_get", new=AsyncMock(return_value="1")
            ) as cache_get,
            patch(
                "app.modules.auth.service.RefreshTokenRepository"
            ) as token_repository_cls,
        ):
            token_repository = token_repository_cls.return_value
            token_repository.get_by_hash = AsyncMock(return_value=record)
            token_repository.revoke_all_for_user = AsyncMock()

            with self.assertRaises(UnauthorizedError):
                await service.refresh_tokens(self.db, old_token, redis)

        cache_get.assert_awaited_once_with(
            redis, f"revoked:{hash_refresh_token(old_token)}"
        )
        token_repository.get_by_hash.assert_awaited_once_with(
            hash_refresh_token(old_token), for_update=True
        )
        token_repository.revoke_all_for_user.assert_awaited_once_with(
            record.user_id, revoked_at=unittest.mock.ANY
        )
        self.db.commit.assert_awaited_once()

    async def test_refresh_rejects_inactive_user(self):
        record = make_refresh_record()
        user = make_user(is_active=False)
        with (
            patch("app.modules.auth.service.UserRepository") as user_repository_cls,
            patch(
                "app.modules.auth.service.RefreshTokenRepository"
            ) as token_repository_cls,
        ):
            user_repository_cls.return_value.get = AsyncMock(return_value=user)
            token_repository = token_repository_cls.return_value
            token_repository.get_by_hash = AsyncMock(return_value=record)
            token_repository.add = AsyncMock()

            with self.assertRaises(UnauthorizedError):
                await service.refresh_tokens(self.db, "old-refresh-token")

        token_repository.add.assert_not_awaited()
        self.db.commit.assert_not_awaited()

    async def test_logout_revokes_refresh_token(self):
        record = make_refresh_record()
        with patch(
            "app.modules.auth.service.RefreshTokenRepository"
        ) as token_repository_cls:
            token_repository = token_repository_cls.return_value
            token_repository.get_by_hash = AsyncMock(return_value=record)
            token_repository.flush = AsyncMock()

            await service.revoke_refresh_token(self.db, "old-refresh-token")

        self.assertIsNotNone(record.revoked_at)
        self.db.commit.assert_awaited_once()

    async def test_logout_with_redis_sets_revocation_cache(self):
        record = make_refresh_record()
        redis = AsyncMock()
        with (
            patch(
                "app.modules.auth.service.RefreshTokenRepository"
            ) as token_repository_cls,
            patch(
                "app.modules.auth.service.cache_setex", new=AsyncMock()
            ) as mock_cache_setex,
        ):
            token_repository = token_repository_cls.return_value
            token_repository.get_by_hash = AsyncMock(return_value=record)
            token_repository.flush = AsyncMock()

            await service.revoke_refresh_token(
                self.db, "old-refresh-token", redis=redis
            )

        self.assertIsNotNone(record.revoked_at)
        mock_cache_setex.assert_awaited_once()
        self.db.commit.assert_awaited_once()

    async def test_logout_is_idempotent_for_unknown_token(self):
        with patch(
            "app.modules.auth.service.RefreshTokenRepository"
        ) as token_repository_cls:
            token_repository_cls.return_value.get_by_hash = AsyncMock(return_value=None)

            await service.revoke_refresh_token(self.db, "unknown-token")

        self.db.commit.assert_not_awaited()

    def test_scopes_for_known_and_unknown_roles(self):
        self.assertEqual(
            service.scopes_for_role("admin"),
            [],
        )
        self.assertEqual(service.scopes_for_role("user"), ["items:read"])
        self.assertEqual(service.scopes_for_role("unknown"), [])


if __name__ == "__main__":
    unittest.main()
