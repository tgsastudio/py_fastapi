import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from pwdlib import PasswordHash
from pydantic import BaseModel, Field

from app.core.config import settings

ACCESS_TOKEN_TYPE = "access"
ADMIN_ACCESS_TOKEN_TYPE = "admin_access"

_password_hash = PasswordHash.recommended()
# A real hash is kept around so failed lookups take similar time to valid ones,
# which makes user enumeration through response timing harder.
_DUMMY_PASSWORD_HASH = _password_hash.hash("timing-attack-dummy-password")


class CurrentUser(BaseModel):
    subject: str
    scopes: list[str] = Field(default_factory=list)


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return _password_hash.verify(plain_password, hashed_password)


def verify_password_or_dummy(plain_password: str, hashed_password: str | None) -> bool:
    """Verify a password, using a dummy hash when the account does not exist."""
    if hashed_password is None:
        verify_password(plain_password, _DUMMY_PASSWORD_HASH)
        return False
    return verify_password(plain_password, hashed_password)


def create_access_token(
    subject: str,
    *,
    scopes: list[str] | None = None,
    expires_minutes: int | None = None,
    token_type: str = ACCESS_TOKEN_TYPE,
) -> str:
    issued_at = datetime.now(UTC)
    expire = issued_at + timedelta(
        minutes=expires_minutes or settings.access_token_expire_minutes
    )
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "scopes": scopes or [],
        "iat": issued_at,
        "jti": uuid.uuid4().hex,
        "exp": expire,
    }
    return jwt.encode(
        payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm
    )


def decode_token(token: str, *, expected_type: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "type", "iat", "exp"]},
    )
    if expected_type is not None and payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("Unexpected token type")
    return payload


def decode_access_token(token: str) -> dict[str, Any]:
    return decode_token(token, expected_type=ACCESS_TOKEN_TYPE)


def decode_admin_access_token(token: str) -> dict[str, Any]:
    return decode_token(token, expected_type=ADMIN_ACCESS_TOKEN_TYPE)


def generate_refresh_token() -> str:
    """Create an opaque, high-entropy refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    """Hash a refresh token for storage; the plaintext is never persisted."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
