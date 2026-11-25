import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import AppError

logger = logging.getLogger(__name__)


def _error_payload(code: str, message: str, details: Any = None) -> dict[str, Any]:
    """組裝全站統一的錯誤回應結構。"""
    return {"error": {"code": code, "message": message, "details": details}}


async def app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """處理自訂 AppError；401 回應預設補上 WWW-Authenticate: Bearer 標頭。"""
    if not isinstance(exc, AppError):
        raise exc
    headers = exc.headers
    if headers is None and exc.status_code == status.HTTP_401_UNAUTHORIZED:
        headers = {"WWW-Authenticate": "Bearer"}
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_payload(exc.code, exc.message, jsonable_encoder(exc.details)),
        headers=headers,
    )


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, StarletteHTTPException):
        raise exc
    code = {
        status.HTTP_404_NOT_FOUND: "not_found",
        status.HTTP_405_METHOD_NOT_ALLOWED: "method_not_allowed",
    }.get(exc.status_code, "http_error")
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_payload(code, str(exc.detail)),
        headers=exc.headers,
    )


async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):
        raise exc
    # 剔除 input 欄位，避免回顯使用者輸入的敏感資料（如密碼明文）
    details = [{k: v for k, v in err.items() if k != "input"} for err in exc.errors()]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=_error_payload(
            "validation_error",
            "Request validation failed",
            jsonable_encoder(details),
        ),
    )


async def integrity_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """將資料庫約束例外轉換為語意明確的 HTTP 狀態碼，不對外暴露底層 SQL 細節。"""
    if not isinstance(exc, IntegrityError):
        raise exc
    orig = getattr(exc, "orig", None)
    pgcode = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    logger.warning("Database integrity error with sqlstate=%s", pgcode)

    # PostgreSQL 錯誤碼：23505 為唯一鍵衝突、23503 為外鍵約束違反
    if pgcode == "23505":
        code = "conflict"
        status_code = status.HTTP_409_CONFLICT
    elif pgcode == "23503":
        code = "foreign_key_violation"
        status_code = status.HTTP_400_BAD_REQUEST
    else:
        exc_str = str(exc).lower()
        if "unique" in exc_str or "duplicate" in exc_str:
            code = "conflict"
            status_code = status.HTTP_409_CONFLICT
        else:
            code = "conflict"
            status_code = status.HTTP_409_CONFLICT
    return JSONResponse(
        status_code=status_code,
        content=_error_payload(code, "Database constraint violated"),
    )


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """攔截所有未預期例外：詳細堆疊僅記錄於伺服器日誌，對外一律回傳通用 500。"""
    request_id = getattr(request.state, "request_id", None)
    logger.error(
        "Unhandled exception method=%s path=%s request_id=%s",
        request.method,
        request.url.path,
        request_id,
        exc_info=exc,
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=_error_payload("internal_error", "Internal server error"),
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(IntegrityError, integrity_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)
