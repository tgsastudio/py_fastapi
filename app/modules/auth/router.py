from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUserDep, RedisDep, SessionDep
from app.api.schemas import (
    error_example,
    error_response,
    validation_error_example,
)
from app.modules.auth import service as auth_service
from app.modules.auth.schemas import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    TokenPair,
)
from app.modules.users.schemas import UserCreate, UserRead

router = APIRouter(prefix="/auth", tags=["auth"])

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
    },
)
async def register(payload: UserCreate, db: SessionDep) -> UserRead:
    return await auth_service.register_user(db, payload)


@router.post(
    "/login",
    response_model=TokenPair,
    summary="登入並取得 token",
    description=(
        "以 email 與密碼兌換 token pair。\n\n"
        "* `access_token` 為簽章 JWT，有效期 `ACCESS_TOKEN_EXPIRE_MINUTES`（預設 30 分鐘）。\n"
        "* `refresh_token` 為 opaque token，有效期 `REFRESH_TOKEN_EXPIRE_DAYS`（預設 7 天）。\n"
        "* 無論 email 是否存在，錯誤的憑證都回傳相同的 `401`。"
    ),
    response_description="新的 access / refresh token pair。",
    operation_id="auth_login",
    responses={
        401: error_response(
            "Email 或密碼不正確。",
            example=error_example("unauthorized", "Invalid email or password"),
        ),
        403: error_response(
            "帳號存在但已被停用。",
            example=error_example("forbidden", "Account is inactive"),
        ),
        422: VALIDATION_RESPONSE,
    },
)
async def login(payload: LoginRequest, db: SessionDep) -> TokenPair:
    user = await auth_service.authenticate_user(db, payload)
    return await auth_service.issue_tokens(db, user)


@router.post(
    "/refresh",
    response_model=TokenPair,
    summary="輪換 refresh token",
    description=(
        "以有效的 refresh token 兌換新的 token pair。\n\n"
        "* 送出的 refresh token 會被撤銷（rotation）。\n"
        "* 重複使用已輪換或已撤銷的 token，會撤銷該使用者所有 session 並回傳 `401`。"
    ),
    response_description="新的 access / refresh token pair。",
    operation_id="auth_refresh",
    responses={
        401: error_response(
            "refresh token 無效、已過期或已撤銷。",
            example=error_example("unauthorized", "Invalid refresh token"),
        ),
        422: VALIDATION_RESPONSE,
    },
)
async def refresh(
    payload: RefreshRequest,
    db: SessionDep,
    redis: RedisDep,
) -> TokenPair:
    return await auth_service.refresh_tokens(db, payload.refresh_token, redis)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="撤銷 refresh token",
    description=(
        "撤銷指定的 refresh token。\n\n"
        "此端點具冪等性：未知或已撤銷的 token 仍回傳 `204`。\n\n"
        "access token 為 stateless，在到期前持續有效。"
    ),
    response_description="refresh token 已撤銷（或原本即無效）。",
    operation_id="auth_logout",
    responses={422: VALIDATION_RESPONSE},
)
async def logout(
    payload: LogoutRequest,
    db: SessionDep,
    redis: RedisDep,
) -> Response:
    await auth_service.revoke_refresh_token(db, payload.refresh_token, redis)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
async def me(
    current_user: CurrentUserDep,
    db: SessionDep,
    redis: RedisDep,
) -> UserRead:
    # 直接使用原有的 get_profile 查詢，保持一致性
    # (若未來希望加入 Redis 快取 is_active，可在這裡於呼叫 get_profile 前檢查
    #  cache_key = f"user:active:{current_user.subject}"
    #  並在管理員停用帳號時用 DEL 清除該 key)
    return await auth_service.get_profile(db, current_user.subject)
