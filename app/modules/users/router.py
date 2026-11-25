from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentUserDep, SessionDep, rate_limit
from app.api.schemas import (
    error_example,
    error_response,
    validation_error_example,
)
from app.core.config import settings
from app.modules.users import service as user_service
from app.modules.users.schemas import UserCreate, UserRead

# 對外路徑與 OpenAPI tag 維持在 /auth，使用者相關端點僅是實作位置移到 users 模組。
router = APIRouter(prefix="/auth", tags=["auth"])

REGISTER_RATE_LIMIT = [
    Depends(
        rate_limit(
            "auth_register",
            max_requests=settings.auth_rate_limit_requests,
            window_seconds=settings.auth_rate_limit_window_seconds,
        )
    )
]

VALIDATION_RESPONSE = error_response(
    "請求內容驗證失敗。",
    example=validation_error_example(
        location="body",
        field="password",
        error_type="string_too_short",
        message="String should have at least 8 characters",
        input_value="short",
    ),
)


@router.post(
    "/register",
    dependencies=REGISTER_RATE_LIMIT,
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    summary="註冊新使用者",
    description=(
        "建立新的使用者帳號。\n\n"
        "* Email 會轉為小寫，且必須唯一。\n"
        "* 密碼長度至少為 `PASSWORD_MIN_LENGTH` 字元（預設 8），最多 128 字元。\n"
        "* 新帳號預設取得 `user` 角色。\n"
        "* 回應絕不含密碼雜湊。"
    ),
    response_description="已建立的使用者資料。",
    operation_id="auth_register",
    responses={
        409: error_response(
            "該 email 的帳號已存在。",
            example=error_example("conflict", "Email is already registered"),
        ),
        422: VALIDATION_RESPONSE,
        429: error_response(
            "請求過於頻繁，請稍後再試。",
            example=error_example(
                "too_many_requests", "Too many requests. Please try again later."
            ),
        ),
    },
)
async def register(payload: UserCreate, db: SessionDep) -> UserRead:
    return await user_service.register_user(db, payload)


@router.get(
    "/me",
    response_model=UserRead,
    summary="取得目前使用者",
    description=(
        "回傳 Bearer access token 所識別的使用者資料。\n\n"
        "需送出 `Authorization: Bearer <access_token>`。"
    ),
    response_description="已認證使用者的資料。",
    operation_id="auth_me",
    responses={
        401: error_response(
            "access token 缺失、無效或已過期。",
            example=error_example("unauthorized", "Invalid or expired token"),
        ),
        403: error_response(
            "帳號已被停用。",
            example=error_example("forbidden", "Account is inactive"),
        ),
    },
)
async def me(current_user: CurrentUserDep, db: SessionDep) -> UserRead:
    return await user_service.get_profile(db, current_user.subject)
