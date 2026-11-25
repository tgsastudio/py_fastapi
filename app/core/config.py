from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET = "dev-insecure-secret-change-me-please-override"
# JWT secret 最短長度（依 RFC 7518，HS256 金鑰至少 32 bytes）
_JWT_MIN_KEY_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "FastAPI E-commerce API"
    app_env: str = "local"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    cors_origins: str = ""

    database_url: SecretStr = Field(
        default=SecretStr(
            "postgresql+asyncpg://py_fastapi_app:py_fastapi_app@localhost:5432/py_fastapi"
        )
    )
    migration_database_url: SecretStr | None = None
    redis_url: SecretStr = Field(default=SecretStr("redis://localhost:6379/0"))

    # DB 連線池設定（可透過環境變數覆寫）
    db_pool_size: int = Field(default=20, ge=1, le=200)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_recycle: int = Field(default=1800, ge=60)
    db_pool_timeout: int = Field(default=30, ge=5)

    jwt_secret_key: SecretStr = Field(default=SecretStr(DEFAULT_JWT_SECRET))
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_expire_minutes: int = Field(default=30, ge=1, le=1440)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=365)
    password_min_length: int = Field(default=8, ge=8, le=128)

    # 認證端點速率限制與失敗鎖定設定
    auth_rate_limit_requests: int = Field(default=20, ge=1, le=1000)
    admin_auth_rate_limit_requests: int = Field(default=10, ge=1, le=1000)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    auth_login_max_failures: int = Field(default=10, ge=1, le=100)
    admin_login_max_failures: int = Field(default=5, ge=1, le=100)
    auth_login_lockout_seconds: int = Field(default=900, ge=60, le=86400)

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip() for origin in self.cors_origins.split(",") if origin.strip()
        ]

    @property
    def alembic_database_url(self) -> str:
        """優先使用專用的 migration 帳號執行 Alembic，與執行期應用程式帳號分離權限。"""
        target = self.migration_database_url or self.database_url
        return target.get_secret_value()

    @property
    def is_local(self) -> bool:
        """判斷是否為本機／開發／測試環境（用於控制 OpenAPI 開放與金鑰檢查寬鬆度）。"""
        return self.app_env.lower() in {"local", "dev", "development", "test"}

    @model_validator(mode="after")
    def _validate_jwt_secret_key(self) -> "Settings":
        # 正式／預發環境強制要求設定足夠長度的自訂 JWT 金鑰，禁止沿用預設值
        key = self.jwt_secret_key.get_secret_value().strip()
        if not self.is_local:
            if key == DEFAULT_JWT_SECRET or len(key) < _JWT_MIN_KEY_LENGTH:
                raise ValueError(
                    f"JWT_SECRET_KEY must be configured with at least "
                    f"{_JWT_MIN_KEY_LENGTH} characters outside local environments"
                )
        elif not key:
            raise ValueError("JWT_SECRET_KEY cannot be empty")
        return self

    @model_validator(mode="after")
    def _validate_cors_origins(self) -> "Settings":
        # 啟用 allow_credentials=True 時，禁止使用萬用字元 '*' 以防止跨站憑證外洩
        for origin in self.cors_origin_list:
            if origin == "*":
                raise ValueError(
                    "CORS wildcard '*' is prohibited when allow_credentials=True"
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
