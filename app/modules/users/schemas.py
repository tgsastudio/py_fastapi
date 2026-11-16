from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.config import settings


class UserCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"email": "user@example.com", "password": "StrongPass123!"}]
        }
    )

    email: EmailStr = Field(
        description="Account email. Stored in lowercase and must be unique."
    )
    password: str = Field(
        min_length=settings.password_min_length,
        max_length=128,
        description="Plain-text password. Hashed with Argon2id before storage.",
    )


class UserRead(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": 1,
                    "email": "user@example.com",
                    "role": "user",
                    "is_active": True,
                    "created_at": "2026-01-01T00:00:00Z",
                }
            ]
        },
    )

    id: int = Field(description="User identifier.")
    email: EmailStr = Field(description="Account email.")
    role: str = Field(
        description="Role used to derive token scopes (`user` or `admin`)."
    )
    is_active: bool = Field(
        description="Disabled accounts cannot log in or refresh tokens."
    )
    created_at: datetime = Field(description="Account creation timestamp (UTC).")
