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
    "Request body validation failed.",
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
    summary="Register a new user",
    description=(
        "Create a new user account.\n\n"
        "* Email is normalized to lowercase and must be unique.\n"
        "* Passwords must be at least `PASSWORD_MIN_LENGTH` characters "
        "(default 8) and at most 128 characters.\n"
        "* New accounts receive the `user` role.\n"
        "* The response never contains the password hash."
    ),
    response_description="The created user profile.",
    operation_id="auth_register",
    responses={
        409: error_response(
            "An account with this email already exists.",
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
    summary="Log in and issue tokens",
    description=(
        "Exchange an email and password for a token pair.\n\n"
        "* `access_token` is a signed JWT valid for "
        "`ACCESS_TOKEN_EXPIRE_MINUTES` (default 30 minutes).\n"
        "* `refresh_token` is an opaque token valid for "
        "`REFRESH_TOKEN_EXPIRE_DAYS` (default 7 days).\n"
        "* Invalid credentials return the same `401` response whether the email "
        "exists or not."
    ),
    response_description="A new access/refresh token pair.",
    operation_id="auth_login",
    responses={
        401: error_response(
            "Invalid email or password.",
            example=error_example("unauthorized", "Invalid email or password"),
        ),
        403: error_response(
            "The account exists but is disabled.",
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
    summary="Rotate a refresh token",
    description=(
        "Exchange a valid refresh token for a new token pair.\n\n"
        "* The presented refresh token is revoked (rotation).\n"
        "* Reusing an already-rotated or revoked token revokes every active "
        "session for the user and returns `401`."
    ),
    response_description="A new access/refresh token pair.",
    operation_id="auth_refresh",
    responses={
        401: error_response(
            "Refresh token is invalid, expired, or revoked.",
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
    summary="Revoke a refresh token",
    description=(
        "Revoke the supplied refresh token.\n\n"
        "This endpoint is idempotent: unknown or already-revoked tokens still "
        "return `204`.\n\n"
        "Access tokens are stateless and remain valid until they expire."
    ),
    response_description="Refresh token revoked (or already inactive).",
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
    summary="Get the current user",
    description=(
        "Return the profile of the user identified by the Bearer access "
        "token.\n\n"
        "Send `Authorization: Bearer <access_token>`."
    ),
    response_description="The authenticated user's profile.",
    operation_id="auth_me",
    responses={
        401: error_response(
            "Missing, invalid, or expired access token.",
            example=error_example("unauthorized", "Invalid or expired token"),
        ),
        403: error_response(
            "The account is disabled.",
            example=error_example("forbidden", "Account is inactive"),
        ),
    },
)
async def me(
    current_user: CurrentUserDep,
    db: SessionDep,
    redis: RedisDep,
) -> UserRead:
    # 直接使用原有的 get_profile 查詢，保持邇一性
    # (若未來希望加入 Redis 快取 is_active，可在這裡於呼叫 get_profile 前檢查
    #  cache_key = f"user:active:{current_user.subject}"
    #  並在管理員停用帳號時用 DEL 清除該 key)
    return await auth_service.get_profile(db, current_user.subject)
