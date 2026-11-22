from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.config import settings


class UserCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"email": "user@example.com", "password": "StrongPass123!"}]
        }
    )

    email: EmailStr = Field(description="帳號 email。會以小寫儲存，且必須唯一。")
    password: str = Field(
        min_length=settings.password_min_length,
        max_length=128,
        description="純文字密碼。儲存前以 Argon2id 雜湊。",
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

    id: int = Field(description="使用者識別碼。")
    email: EmailStr = Field(description="帳號 email。")
    role: str = Field(description="用於衍生 token scopes 的角色（`user` 或 `admin`）。")
    is_active: bool = Field(description="停用後無法登入或刷新 token。")
    created_at: datetime = Field(description="帳號建立時間（UTC）。")
