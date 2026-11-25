import unittest
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin
from app.core.config import Settings
from app.core.exceptions import (
    ForbiddenError,
    TooManyRequestsError,
    UnauthorizedError,
)
from app.core.rate_limit import (
    check_login_lockout,
    clear_login_failures,
    enforce_rate_limit,
    record_login_failure,
)
from app.core.security import (
    ADMIN_ACCESS_TOKEN_TYPE,
    create_access_token,
    hash_password,
)
from app.main import create_app
from app.modules.admin import service as admin_service
from app.modules.admin.models import AdminModel
from app.modules.admin.schemas import AdminLoginRequest
from app.modules.auth import service as auth_service
from app.modules.auth.schemas import LoginRequest
from app.modules.catalog.schemas import ProductCreate, SkuCreate


def _make_admin(*, admin_id: int = 17, is_active: bool = True) -> AdminModel:
    admin = AdminModel()
    admin.id = admin_id
    admin.email = "admin@example.com"
    admin.hashed_password = hash_password("AdminPassword123!")
    admin.is_active = is_active
    admin.created_at = datetime.now(UTC)
    admin.updated_at = admin.created_at
    return admin


class AdminActiveStatusDependencyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.db = AsyncMock(spec=AsyncSession)

    async def test_get_current_admin_accepts_active_admin(self) -> None:
        token = create_access_token(
            "17",
            scopes=["catalog:write"],
            token_type=ADMIN_ACCESS_TOKEN_TYPE,
        )
        creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        with patch("app.api.deps.AdminRepository") as repo_cls:
            repo_cls.return_value.get = AsyncMock(
                return_value=_make_admin(is_active=True)
            )

            current = await get_current_admin(creds, self.db)

        self.assertEqual(current.subject, "17")
        self.assertEqual(current.scopes, ["catalog:write"])

    async def test_get_current_admin_rejects_deactivated_admin_immediately(
        self,
    ) -> None:
        token = create_access_token(
            "17",
            scopes=["catalog:write"],
            token_type=ADMIN_ACCESS_TOKEN_TYPE,
        )
        creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        with patch("app.api.deps.AdminRepository") as repo_cls:
            repo_cls.return_value.get = AsyncMock(
                return_value=_make_admin(is_active=False)
            )

            with self.assertRaises(ForbiddenError):
                await get_current_admin(creds, self.db)

    async def test_get_current_admin_rejects_deleted_admin(self) -> None:
        token = create_access_token(
            "17",
            scopes=["catalog:write"],
            token_type=ADMIN_ACCESS_TOKEN_TYPE,
        )
        creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        with patch("app.api.deps.AdminRepository") as repo_cls:
            repo_cls.return_value.get = AsyncMock(return_value=None)

            with self.assertRaises(UnauthorizedError):
                await get_current_admin(creds, self.db)


class RateLimitAndLockoutTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.db = AsyncMock(spec=AsyncSession)

    async def test_enforce_rate_limit_allows_within_limit_and_blocks_over_limit(
        self,
    ) -> None:
        redis = MagicMock(spec=Redis)
        redis.eval = AsyncMock(side_effect=[[1, 60], [2, 55], [3, 42]])

        await enforce_rate_limit(
            redis, key="ratelimit:test:1.2.3.4", max_requests=2, window_seconds=60
        )
        await enforce_rate_limit(
            redis, key="ratelimit:test:1.2.3.4", max_requests=2, window_seconds=60
        )
        with self.assertRaises(TooManyRequestsError) as ctx:
            await enforce_rate_limit(
                redis, key="ratelimit:test:1.2.3.4", max_requests=2, window_seconds=60
            )

        self.assertEqual(ctx.exception.status_code, 429)
        self.assertEqual(ctx.exception.headers, {"Retry-After": "42"})
        self.assertEqual(redis.eval.await_count, 3)

    async def test_enforce_rate_limit_degrades_gracefully_on_redis_error(self) -> None:
        redis = MagicMock(spec=Redis)
        redis.eval = AsyncMock(side_effect=RedisError("down"))

        await enforce_rate_limit(
            redis, key="ratelimit:test:1.2.3.4", max_requests=1, window_seconds=60
        )

    async def test_login_lockout_blocks_before_password_verification(self) -> None:
        redis = MagicMock(spec=Redis)
        redis.get = AsyncMock(return_value="10")
        redis.ttl = AsyncMock(return_value=300)

        with (
            patch("app.modules.auth.service.UserRepository") as user_repo_cls,
            self.assertRaises(TooManyRequestsError) as ctx,
        ):
            await auth_service.authenticate_user(
                self.db,
                LoginRequest(email="user@example.com", password="any"),
                redis=redis,
                client_ip="203.0.113.10",
            )

        self.assertEqual(ctx.exception.headers, {"Retry-After": "300"})
        redis.get.assert_awaited_once_with(
            "auth:fail:member:203.0.113.10:user@example.com"
        )
        user_repo_cls.assert_not_called()

    async def test_login_lockout_heals_missing_ttl(self) -> None:
        redis = MagicMock(spec=Redis)
        redis.get = AsyncMock(return_value="10")
        redis.ttl = AsyncMock(return_value=-1)
        redis.expire = AsyncMock()

        with self.assertRaises(TooManyRequestsError) as ctx:
            await check_login_lockout(
                redis,
                scope="member",
                client_ip="203.0.113.10",
                identifier="user@example.com",
                max_failures=10,
                lockout_seconds=900,
            )

        self.assertEqual(ctx.exception.headers, {"Retry-After": "900"})
        redis.expire.assert_awaited_once_with(
            "auth:fail:member:203.0.113.10:user@example.com", 900
        )

    async def test_admin_login_lockout_is_scoped_by_ip_and_email(self) -> None:
        redis = MagicMock(spec=Redis)
        redis.get = AsyncMock(return_value="5")
        redis.ttl = AsyncMock(return_value=600)

        with (
            patch("app.modules.admin.service.AdminRepository") as admin_repo_cls,
            self.assertRaises(TooManyRequestsError),
        ):
            await admin_service.authenticate_admin(
                self.db,
                AdminLoginRequest(email="admin@example.com", password="any"),
                redis=redis,
                client_ip="198.51.100.5",
            )

        redis.get.assert_awaited_once_with(
            "auth:fail:admin:198.51.100.5:admin@example.com"
        )
        admin_repo_cls.assert_not_called()

    async def test_record_and_clear_login_failures(self) -> None:
        redis = MagicMock(spec=Redis)
        redis.eval = AsyncMock(return_value=1)
        redis.delete = AsyncMock()

        await record_login_failure(
            redis,
            scope="member",
            client_ip="10.0.0.1",
            identifier="u@example.com",
            lockout_seconds=900,
        )
        await clear_login_failures(
            redis,
            scope="member",
            client_ip="10.0.0.1",
            identifier="u@example.com",
        )

        redis.eval.assert_awaited_once()
        eval_args = redis.eval.await_args.args
        self.assertEqual(eval_args[1], 1)
        self.assertEqual(eval_args[2], "auth:fail:member:10.0.0.1:u@example.com")
        self.assertEqual(eval_args[3], 900)
        redis.delete.assert_awaited_once_with("auth:fail:member:10.0.0.1:u@example.com")

    async def test_check_login_lockout_ignores_none_redis(self) -> None:
        await check_login_lockout(
            None,
            scope="member",
            client_ip="10.0.0.1",
            identifier="u@example.com",
            max_failures=5,
            lockout_seconds=900,
        )


class ConfigAndInputHardeningTests(unittest.TestCase):
    def test_settings_rejects_disallowed_jwt_algorithm(self) -> None:
        with self.assertRaises(ValidationError):
            Settings(jwt_algorithm="none")  # type: ignore[arg-type]

    def test_settings_masks_secrets_in_repr(self) -> None:
        secret = "super-secret-production-key-at-least-32-chars"
        cfg = Settings(
            app_env="production",
            jwt_secret_key=secret,  # type: ignore[arg-type]
        )
        self.assertNotIn(secret, repr(cfg))
        self.assertEqual(cfg.jwt_secret_key.get_secret_value(), secret)

    def test_create_app_hides_openapi_outside_local(self) -> None:
        prod_settings = Settings(
            app_env="production",
            jwt_secret_key="a" * 32,  # type: ignore[arg-type]
        )
        with patch("app.main.settings", prod_settings):
            prod_app = create_app()
        self.assertIsNone(prod_app.docs_url)
        self.assertIsNone(prod_app.redoc_url)
        self.assertIsNone(prod_app.openapi_url)

    def test_catalog_schemas_enforce_length_bounds(self) -> None:
        with self.assertRaises(ValidationError):
            ProductCreate(name="T-shirt", description="x" * 2049)
        with self.assertRaises(ValidationError):
            SkuCreate(
                sku_code="SKU-1",
                price=10,  # type: ignore[arg-type]
                attribute_value_ids=list(range(1, 52)),
            )


if __name__ == "__main__":
    unittest.main()
