from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET = "dev-insecure-secret-change-me-please-override"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "FastAPI E-commerce API"
    app_env: str = "local"
    debug: bool = False
    log_level: str = "INFO"
    cors_origins: str = ""

    database_url: str = (
        "postgresql+asyncpg://py_fastapi_app:py_fastapi_app@localhost:5432/py_fastapi"
    )
    migration_database_url: str | None = None
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret_key: str = DEFAULT_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=30, ge=1, le=1440)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=365)
    password_min_length: int = Field(default=8, ge=8, le=128)

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip() for origin in self.cors_origins.split(",") if origin.strip()
        ]

    @property
    def alembic_database_url(self) -> str:
        """Use a dedicated migration account instead of the app account."""
        return self.migration_database_url or self.database_url

    @property
    def is_local(self) -> bool:
        return self.app_env.lower() in {"local", "dev", "development", "test"}

    @model_validator(mode="after")
    def _reject_insecure_jwt_secret(self) -> "Settings":
        if not self.is_local and self.jwt_secret_key == DEFAULT_JWT_SECRET:
            raise ValueError(
                "JWT_SECRET_KEY must be configured outside local environments"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
