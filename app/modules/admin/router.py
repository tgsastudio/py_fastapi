from fastapi import APIRouter

from app.api.deps import SessionDep
from app.modules.admin import service as admin_service
from app.modules.admin.schemas import AdminLoginRequest, AdminToken

router = APIRouter(prefix="/admin/auth", tags=["admin-auth"])


@router.post(
    "/login",
    response_model=AdminToken,
    summary="管理員登入",
    description=(
        "以管理員資料表中的帳號密碼登入。只會簽發管理員專用 access token；"
        "此 token 不可用於會員端點。管理員帳號需透過受控的命令列流程建立。"
    ),
)
async def login(payload: AdminLoginRequest, db: SessionDep) -> AdminToken:
    return await admin_service.authenticate_admin(db, payload)
