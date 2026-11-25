from fastapi import APIRouter, Depends

from app.api.deps import ClientIpDep, RedisDep, SessionDep, rate_limit
from app.api.schemas import error_example, error_response
from app.core.config import settings
from app.modules.admin import service as admin_service
from app.modules.admin.schemas import AdminLoginRequest, AdminToken

router = APIRouter(prefix="/admin/auth", tags=["admin-auth"])
ADMIN_LOGIN_RATE_LIMIT = [
    Depends(
        rate_limit(
            "admin_auth_login",
            max_requests=settings.admin_auth_rate_limit_requests,
            window_seconds=settings.auth_rate_limit_window_seconds,
        )
    )
]


@router.post(
    "/login",
    dependencies=ADMIN_LOGIN_RATE_LIMIT,
    response_model=AdminToken,
    summary="管理員登入",
    description=(
        "以管理員資料表中的帳號密碼登入。只會簽發管理員專用 access token；"
        "此 token 不可用於會員端點。管理員帳號需透過受控的命令列流程建立。"
    ),
    responses={
        401: error_response(
            "Email 或密碼不正確。",
            example=error_example("unauthorized", "Invalid email or password"),
        ),
        403: error_response(
            "管理員帳號已停用。",
            example=error_example("forbidden", "Account is inactive"),
        ),
        429: error_response(
            "請求過於頻繁，請稍後再試。",
            example=error_example(
                "too_many_requests", "Too many requests. Please try again later."
            ),
        ),
    },
)
async def login(
    payload: AdminLoginRequest,
    db: SessionDep,
    redis: RedisDep,
    client_ip: ClientIpDep,
) -> AdminToken:
    return await admin_service.authenticate_admin(
        db, payload, redis=redis, client_ip=client_ip
    )
