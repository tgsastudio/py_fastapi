import logging
import re
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("app.access")
_REQUEST_ID_REGEX = re.compile(r"^[a-zA-Z0-9_\-]{1,64}$")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """為每個請求附加追蹤用 Request ID、安全回應標頭並記錄存取日誌。"""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        # 驗證用戶端傳入的 X-Request-ID 格式，防止日誌注入（Log Injection）
        client_request_id = request.headers.get("X-Request-ID")
        if client_request_id and _REQUEST_ID_REGEX.match(client_request_id):
            request_id = client_request_id
        else:
            request_id = uuid.uuid4().hex
        request.state.request_id = request_id
        start = time.perf_counter()

        try:
            response = await call_next(request)
        except Exception:
            duration_ms = (time.perf_counter() - start) * 1000
            logger.exception(
                "request failed method=%s path=%s duration_ms=%.2f request_id=%s",
                request.method,
                request.url.path,
                duration_ms,
                request_id,
            )
            raise

        duration_ms = (time.perf_counter() - start) * 1000
        response.headers["X-Request-ID"] = request_id
        # 附加基本 HTTP 安全標頭（防 MIME 嗅探、點擊劫持與 Referer 外洩）
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        # 認證相關端點禁止中介代理與瀏覽器快取回應內容（含 Token）
        if request.url.path.startswith(("/api/v1/auth/", "/api/v1/admin/auth/")):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"
        logger.info(
            "request method=%s path=%s status=%s duration_ms=%.2f request_id=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            request_id,
        )
        return response
