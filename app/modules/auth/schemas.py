from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"email": "user@example.com", "password": "StrongPass123!"}]
        }
    )

    email: EmailStr = Field(description="Account email.")
    password: str = Field(
        min_length=1,
        max_length=128,
        description="Account password.",
    )


class RefreshRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"refresh_token": "opaque-refresh-token"}]}
    )

    refresh_token: str = Field(
        min_length=1,
        max_length=512,
        description="Refresh token returned by login or a previous refresh.",
    )


class LogoutRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"refresh_token": "opaque-refresh-token"}]}
    )

    refresh_token: str = Field(
        min_length=1,
        max_length=512,
        description="Refresh token to revoke.",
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
        description=(
            "Signed JWT access token. Send it as `Authorization: Bearer <token>`."
        )
    )
    refresh_token: str = Field(
        description=(
            "Opaque refresh token. Store it securely; only its SHA-256 hash is "
            "kept server-side."
        )
    )
    token_type: str = Field(
        default="bearer",
        description="Token type; always `bearer`.",
    )
    expires_in: int = Field(description="Access-token lifetime in seconds.")
    refresh_expires_in: int = Field(description="Refresh-token lifetime in seconds.")
