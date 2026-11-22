from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"email": "user@example.com", "password": "StrongPass123!"}]
        }
    )

    email: EmailStr = Field(description="帳號 email。")
    password: str = Field(
        min_length=1,
        max_length=128,
        description="帳號密碼。",
    )


class RefreshRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"refresh_token": "opaque-refresh-token"}]}
    )

    refresh_token: str = Field(
        min_length=1,
        max_length=512,
        description="登入或前次刷新取得的 refresh token。",
    )


class LogoutRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"refresh_token": "opaque-refresh-token"}]}
    )

    refresh_token: str = Field(
        min_length=1,
        max_length=512,
        description="要撤銷的 refresh token。",
    )


class TokenPair(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                    "refresh_token": "3sJ7...opaque...",
                    "token_type": "bearer",
                    "expires_in": 1800,
                    "refresh_expires_in": 604800,
                }
            ]
        }
    )

    access_token: str = Field(
        description=("簽章 JWT access token。以 `Authorization: Bearer <token>` 送出。")
    )
    refresh_token: str = Field(
        description=("opaque refresh token。請妥善保管；伺服器僅保留其 SHA-256 雜湊。")
    )
    token_type: str = Field(
        default="bearer",
        description="Token 類型，固定為 `bearer`。",
    )
    expires_in: int = Field(description="Access token 有效期（秒）。")
    refresh_expires_in: int = Field(description="Refresh token 有效期（秒）。")
