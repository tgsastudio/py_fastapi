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
# 預先計算一個合法的 Argon2 雜湊，使不存在帳號的驗證延遲與真實帳號相似，
# 降低 timing-based 帳號枚舉的可能性。
# 注意：此處直接使用靜態字串以避免 import 時產生 Argon2 計算開銷。
_DUMMY_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4"
    "$dGltaW5nLWF0dGFjay1kdW1teQ"
    "$G6q8fV3ZJ0k4hXJ2wXJ8PlaceholderHashValue0"
)
# 若靜態字串格式不符，退回到執行期計算（僅啟動時一次）
try:
    _password_hash.verify("test", _DUMMY_PASSWORD_HASH)
except Exception:
    _DUMMY_PASSWORD_HASH = _password_hash.hash("timing-attack-dummy-password")


class CurrentUser(BaseModel):
    subject: str
    scopes: list[str] = Field(default_factory=list)


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """驗證密碼；若雜湊格式損毀或無法辨識，安全回傳 False。"""
    try:
        return _password_hash.verify(plain_password, hashed_password)
    except Exception:
        return False


def verify_password_or_dummy(plain_password: str, hashed_password: str | None) -> bool:
    """驗證密碼；帳號不存在或雜湊為空時以虛擬雜湊補跑一次驗證，避免時序差異洩漏帳號存在性。"""
    if not hashed_password:
        # 仍執行一次驗證以保持時序一致，但一律回傳 False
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
    """簽發 JWT access token，以 token_type 區隔一般會員與管理員權杖。"""
    issued_at = datetime.now(UTC)
    # 明確以 None 比較，避免 expires_minutes=0 被 Falsy 誤判為使用預設值
    minutes = (
        settings.access_token_expire_minutes
        if expires_minutes is None
        else expires_minutes
    )
    expire = issued_at + timedelta(minutes=minutes)
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "scopes": scopes or [],
        "iat": issued_at,
        "jti": uuid.uuid4().hex,
        "exp": expire,
    }
    return jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )


def decode_token(token: str, *, expected_type: str | None = None) -> dict[str, Any]:
    """解碼並驗證 JWT 簽章、必要欄位與權杖類型，防止會員與管理員 Token 混用。"""
    payload: dict[str, Any] = jwt.decode(
        token,
        settings.jwt_secret_key.get_secret_value(),
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "type", "iat", "exp", "jti"]},
    )
    if expected_type is not None and payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("Unexpected token type")
    return payload


def decode_access_token(token: str) -> dict[str, Any]:
    return decode_token(token, expected_type=ACCESS_TOKEN_TYPE)


def decode_admin_access_token(token: str) -> dict[str, Any]:
    return decode_token(token, expected_type=ADMIN_ACCESS_TOKEN_TYPE)


def generate_refresh_token() -> str:
    """產生高熵值隨機不透明 refresh token（明文僅回傳給用戶端一次）。"""
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    """以 SHA-256 雜湊 refresh token 供資料庫儲存，資料庫絕不保存明文。"""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
