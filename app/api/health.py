import asyncio
import logging

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.api.deps import RedisDep, SessionDep
from app.api.schemas import HealthStatus, ReadinessStatus

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthStatus,
    summary="健康檢查（相容別名）",
    description=(
        "API 行程運作中即回傳 `200`。保留此端點以相容呼叫 `/health` 的既有用戶端。"
    ),
    response_description="API 行程正在運作。",
    operation_id="health_check",
)
async def health() -> HealthStatus:
    return HealthStatus(status="ok")


@router.get(
    "/health/live",
    response_model=HealthStatus,
    summary="存活檢查",
    description=("API 行程運作中即回傳 `200`。不會檢查 PostgreSQL 或 Redis。"),
    response_description="API 行程正在運作。",
    operation_id="health_live",
)
async def live() -> HealthStatus:
    return HealthStatus(status="ok")


@router.get(
    "/health/ready",
    response_model=ReadinessStatus,
    summary="就緒檢查",
    description=(
        "檢查 PostgreSQL 與 Redis。兩者皆可連線時回傳 `200`，"
        "任一相依服務不可用時回傳 `503`。"
    ),
    response_description="目前的相依服務狀態。",
    operation_id="health_ready",
    responses={
        503: {
            "model": ReadinessStatus,
            "description": "一或多個相依服務不可用。",
            "content": {
                "application/json": {
                    "example": {
                        "status": "unavailable",
                        "checks": {"database": "ok", "redis": "error"},
                    }
                }
            },
        }
    },
)
async def ready(
    response: Response,
    db: SessionDep,
    redis: RedisDep,
) -> ReadinessStatus:
    checks: dict[str, str] = {"database": "ok", "redis": "ok"}

    try:
        async with asyncio.timeout(2.0):
            await db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Readiness check failed for database")
        checks["database"] = "error"

    try:
        if redis is None:
            raise RuntimeError("Redis client is not initialized")
        async with asyncio.timeout(2.0):
            await redis.ping()
    except Exception:
        logger.exception("Readiness check failed for redis")
        checks["redis"] = "error"

    healthy = all(value == "ok" for value in checks.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessStatus(
        status="ok" if healthy else "unavailable",
        checks=checks,
    )
