from fastapi import APIRouter, Depends, Response, status

from app.api.deps import ClientIpDep, RedisDep, SessionDep, rate_limit
from app.api.schemas import (
    error_example,
    error_response,
    validation_error_example,
)
from app.core.config import settings
from app.modules.auth import service as auth_service
from app.modules.auth.schemas import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    TokenPair,
)

router = APIRouter(prefix="/auth", tags=["auth"])

RATE_LIMIT_RESPONSE = error_response(
    "請求過於頻繁，請稍後再試。",
    example=error_example(
        "too_many_requests", "Too many requests. Please try again later."
    ),
)
LOGIN_RATE_LIMIT = [
    Depends(
        rate_limit(
            "auth_login",
            max_requests=settings.auth_rate_limit_requests,
            window_seconds=settings.auth_rate_limit_window_seconds,
        )
    )
]
REFRESH_RATE_LIMIT = [
    Depends(
        rate_limit(
            "auth_refresh",
            max_requests=settings.auth_rate_limit_requests,
            window_seconds=settings.auth_rate_limit_window_seconds,
        )
    )
]
LOGOUT_RATE_LIMIT = [
    Depends(
        rate_limit(
            "auth_logout",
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
    "/login",
    dependencies=LOGIN_RATE_LIMIT,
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
        429: RATE_LIMIT_RESPONSE,
    },
)
async def login(
    payload: LoginRequest,
    db: SessionDep,
    redis: RedisDep,
    client_ip: ClientIpDep,
) -> TokenPair:
    user = await auth_service.authenticate_user(
        db, payload, redis=redis, client_ip=client_ip
    )
    return await auth_service.issue_tokens(db, user)


@router.post(
    "/refresh",
    dependencies=REFRESH_RATE_LIMIT,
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
        429: RATE_LIMIT_RESPONSE,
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
    dependencies=LOGOUT_RATE_LIMIT,
    status_code=status.HTTP_204_NO_CONTENT,
    summary="撤銷 refresh token",
    description=(
        "撤銷指定的 refresh token。\n\n"
        "此端點具冪等性：未知或已撤銷的 token 仍回傳 `204`。\n\n"
        "access token 為 stateless，在到期前持續有效。"
    ),
    response_description="refresh token 已撤銷（或原本即無效）。",
    operation_id="auth_logout",
    responses={422: VALIDATION_RESPONSE, 429: RATE_LIMIT_RESPONSE},
)
async def logout(
    payload: LogoutRequest,
    db: SessionDep,
    redis: RedisDep,
) -> Response:
    await auth_service.revoke_refresh_token(db, payload.refresh_token, redis)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
